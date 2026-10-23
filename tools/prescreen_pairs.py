"""二次調査（オルソログ対）の前に、組ごとに PubMed を 1 回検索して、分裂酵母の論文に両方の遺伝子が出てくるかを数える。

    .venv/bin/python tools/prescreen_pairs.py [--limit N]

対象は docs/compare/sp_secondary_worklist.tsv のうち、まだ調べていない組（docs/curation/sp/pairs_not_found.csv と
sample_data/sp/literature/ にない分裂酵母の組）。検索式は
  (上流の名前[tiab] OR 別名[tiab] OR 系統名[All Fields]) AND (下流の名前 …) AND 分裂酵母の絞り込み
名前は DB の遺伝子名・系統名と PomBase の別名（3 文字以上）、手で足した名前（sample_data/sp/protein_names.csv）。
結果は docs/curation/sp/pairs_prescreen.tsv（組・件数・上位の PMID・検索式）。件数 0 の組は文献調査に回さず、
--write-not-found のとき docs/curation/sp/pairs_not_found.csv に「事前検索で 0 件」として加える（担当が読んで調べた記録とは note で区別する）。
検索の結果は docs/curation/sp/pairs_prescreen_cache.json に残し、2 回目からは検索しない。
（PubTator3 の遺伝子の注釈も試したが、分裂酵母の遺伝子はほとんど注釈されず、ヒトの遺伝子に当てられることもあったので使わない。2026-10-23）
"""
import argparse
import csv
import json
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKLIST = ROOT / "docs" / "compare" / "sp_secondary_worklist.tsv"
NOT_FOUND = ROOT / "docs" / "curation" / "sp" / "pairs_not_found.csv"
LITERATURE = ROOT / "sample_data" / "sp" / "literature"
GENES = ROOT / "raw_data" / "sp" / "POMBASE" / "gene_IDs_names_products.tsv"
MANUAL = ROOT / "sample_data" / "sp" / "protein_names.csv"
OUT = ROOT / "docs" / "curation" / "sp" / "pairs_prescreen.tsv"
CACHE = ROOT / "docs" / "curation" / "sp" / "pairs_prescreen_cache.json"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
POMBE = '("Schizosaccharomyces pombe"[MeSH Terms] OR "fission yeast"[tiab] OR pombe[tiab])'
KEY = os.environ.get("NCBI_API_KEY", "") or ((Path.home() / ".ncbi_api_key").read_text().strip()
                                             if (Path.home() / ".ncbi_api_key").exists() else "")
WAIT = 0.11 if KEY else 0.4


def gene_names() -> dict[str, set[str]]:
    """遺伝子名 → 検索に使う名前（[tiab] で引く名前）と系統名。"""
    out: dict[str, set[str]] = {}
    with open(GENES, encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    official = {r["gene_name"].upper() for r in rows if r["gene_name"]}   # 別名がほかの遺伝子の正式名と重なるものは使わない
    for r in rows:
            if r["gene_type"] != "protein coding gene":
                continue
            g = r["gene_name"] or r["gene_systematic_id"]
            names = {g, r["gene_systematic_id"]} | {s.strip() for s in r["synonyms"].split(",")
                                                     if s.strip() and (s.strip().upper() not in official or s.strip().upper() == g.upper())}
            out[g] = {n for n in names if len(n) >= 3}
    if MANUAL.exists():
        with open(MANUAL, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                n = r["name"].strip()
                # 総称（H3・CK1・PP2A など、複数の遺伝子に当たる名前）は検索に使わない
                if len(n) >= 4 and "同上" not in (r.get("note") or "") and r["gene"].strip() in out:
                    out[r["gene"].strip()].add(n)
    return out


def term(names: set[str]) -> str:
    parts = []
    for n in sorted(names):
        n = n.replace('"', "")
        field = "[All Fields]" if re.fullmatch(r"SP[A-Z0-9.]+c?", n, re.I) else "[tiab]"
        parts.append(f'"{n}"{field}')
    return "(" + " OR ".join(parts) + ")"


def esearch(query: str) -> tuple[int, list[str]]:
    params = {"db": "pubmed", "retmode": "json", "retmax": "20", "sort": "relevance", "term": query}
    if KEY:
        params["api_key"] = KEY
    url = EUTILS + "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "PathwaysViewer/1.0"}), timeout=30) as r:
                data = json.load(r)["esearchresult"]
            time.sleep(WAIT)
            return int(data.get("count", 0)), data.get("idlist", [])
        except Exception:  # noqa: BLE001 - 混んでいるときは間をおいて取り直す
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"検索に失敗: {query[:120]}")


def done_pairs() -> set[tuple[str, str]]:
    done = set()
    if NOT_FOUND.exists():
        with open(NOT_FOUND, encoding="utf-8") as f:
            done |= {(r["sp_source"], r["sp_target"]) for r in csv.DictReader(f)}
    for path in LITERATURE.glob("verified_sp_*.csv"):
        with open(path, encoding="utf-8") as f:
            done |= {(r["source_protein"], r["target_protein"]) for r in csv.DictReader(f)}
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="検索する組の数の上限（試すとき）")
    ap.add_argument("--write-not-found", action="store_true", help="0 件の組を pairs_not_found.csv に加える")
    ap.add_argument("--exclude", nargs="*", default=[], help="担当に渡し済みの作業一覧（TSV）。その組は 0 件でも pairs_not_found に書かない")
    args = ap.parse_args()
    names = gene_names()
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    done = done_pairs()
    pairs: dict[tuple[str, str], list[dict]] = {}
    with open(WORKLIST, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            k = (r["sp_source"], r["sp_target"])
            if k not in done:
                pairs.setdefault(k, []).append(r)
    todo = [k for k in pairs if f"{k[0]}|{k[1]}" not in cache]
    if args.limit:
        todo = todo[:args.limit]
    print(f"未調査の組 {len(pairs)}、検索する組 {len(todo)}")
    for i, (a, b) in enumerate(todo, 1):
        if a not in names or b not in names:
            cache[f"{a}|{b}"] = {"count": -1, "pmids": [], "query": "名前を引けない"}
            continue
        q = f"{term(names[a])} AND {term(names[b])} AND {POMBE}"
        n, ids = esearch(q)
        cache[f"{a}|{b}"] = {"count": n, "pmids": ids, "query": q}
        if i % 200 == 0:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            print(f"  {i} / {len(todo)}")
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    rows = []
    for (a, b), recs in pairs.items():
        c = cache.get(f"{a}|{b}")
        if c is None:
            continue
        rows.append({"sp_source": a, "sp_target": b, "sc_pairs": ";".join(f"{r['sc_source']}→{r['sc_target']}" for r in recs),
                     "sp_level": recs[0]["sp_level"], "count": c["count"], "pmids": ";".join(c["pmids"]), "query": c["query"]})
    rows.sort(key=lambda r: (-r["count"], r["sp_source"], r["sp_target"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["sp_source", "sp_target", "sc_pairs", "sp_level", "count", "pmids", "query"], delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    zero = [r for r in rows if r["count"] == 0]
    print(f"検索済みの組 {len(rows)}: 1 件以上 {sum(1 for r in rows if r['count'] > 0)}、0 件 {len(zero)}、"
          f"名前を引けない {sum(1 for r in rows if r['count'] < 0)} → {OUT.relative_to(ROOT)}")
    handed = set()
    for path in args.exclude:
        with open(path, encoding="utf-8") as f:
            handed |= {(r["sp_source"], r["sp_target"]) for r in csv.DictReader(f, delimiter="\t")}
    zero = [r for r in zero if (r["sp_source"], r["sp_target"]) not in handed]
    if args.write_not_found and zero:
        today = date.today().isoformat()
        with open(NOT_FOUND, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            for r in zero:
                for rec in pairs[(r["sp_source"], r["sp_target"])]:
                    w.writerow([r["sp_source"], r["sp_target"], rec["sc_source"], rec["sc_target"], today, "",
                                "事前検索で 0 件（tools/prescreen_pairs.py、両方の名前と分裂酵母の絞り込み）"])
        print(f"0 件の組 {len(zero)} を {NOT_FOUND.relative_to(ROOT)} に加えた")


if __name__ == "__main__":
    main()
