"""分裂酵母にだけ文献のある関係について、出芽酵母のオルソログの組で出芽酵母の論文を事前検索する（新規候補を確かめるため）。

    .venv/bin/python tools/prescreen_sc.py [--write-not-found] [--limit N]

対象は data/compare/relations.tsv の「未調査」で文献が分裂酵母にだけある行の出芽酵母の組。検索式は
  (上流の名前[tiab] OR 別名[tiab] OR 系統名[All Fields]) AND (下流の名前 …) AND 出芽酵母の絞り込み
名前は SGD_features.tab の標準名・系統名・別名（3 文字以上。ほかの遺伝子の標準名と重なる別名は使わない）。
結果は docs/curation/sc_pairs_prescreen.tsv。0 件の組は --write-not-found のとき docs/curation/pairs_not_found.csv
（出芽酵母側の「探して見つからない」記録。tools/compare_species.py が「分裂酵母のみ」の判定に使う）に「事前検索で 0 件」として加える。
1 件以上の組は、出芽酵母の論文に関係が書かれているかを文献調査で確かめる（docs/curation/drafts/rules_pairs_sc.md）。
検索の結果は docs/curation/sc_pairs_prescreen_cache.json に残す。
"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import prescreen_pairs as P  # noqa: E402

RELATIONS = ROOT / "data" / "compare" / "relations.tsv"
SGD = ROOT / "raw_data" / "SGD_features.tab"
NOT_FOUND = ROOT / "docs" / "curation" / "pairs_not_found.csv"
OUT = ROOT / "docs" / "curation" / "sc_pairs_prescreen.tsv"
CACHE = ROOT / "docs" / "curation" / "sc_pairs_prescreen_cache.json"
CEREVISIAE = '("Saccharomyces cerevisiae"[MeSH Terms] OR cerevisiae[tiab] OR "budding yeast"[tiab])'
COLUMNS = ["sc_source", "sc_target", "sp_source", "sp_target", "searched_on", "read_pmids", "note"]


def sgd_names() -> dict[str, set[str]]:
    rows = []
    with open(SGD, encoding="utf-8", errors="replace") as f:
        for line in f:
            c = line.rstrip("\n").split("\t")
            if len(c) > 5 and c[1] == "ORF":
                rows.append((c[4] or c[3], c[3], [a for a in c[5].split("|") if a]))
    official = {g.upper() for g, _, _ in rows}
    out = {}
    for g, sysname, aliases in rows:
        names = {g, sysname} | {a for a in aliases if a.upper() not in official}
        out[g] = {n for n in names if len(n) >= 3}
    return out


def term(names: set[str]) -> str:
    parts = []
    for n in sorted(names):
        n = n.replace('"', "")
        field = "[All Fields]" if n[:1] == "Y" and any(ch.isdigit() for ch in n) and len(n) >= 7 else "[tiab]"
        parts.append(f'"{n}"{field}')
    return "(" + " OR ".join(parts) + ")"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--write-not-found", action="store_true")
    args = ap.parse_args()
    names = sgd_names()
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    done = set()
    if NOT_FOUND.exists():
        with open(NOT_FOUND, encoding="utf-8") as f:
            done = {(r["sc_source"], r["sc_target"]) for r in csv.DictReader(f)}
    pairs: dict[tuple[str, str], list[dict]] = {}
    with open(RELATIONS, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["分類"] == "未調査" and r["文献あり"] == "分裂酵母":
                k = (r["sc_source"], r["sc_target"])
                if k not in done:
                    pairs.setdefault(k, []).append(r)
    todo = [k for k in pairs if f"{k[0]}|{k[1]}" not in cache]
    if args.limit:
        todo = todo[:args.limit]
    print(f"出芽酵母の組 {len(pairs)}、検索する組 {len(todo)}")
    for i, (a, b) in enumerate(todo, 1):
        if a not in names or b not in names:
            cache[f"{a}|{b}"] = {"count": -1, "pmids": [], "query": "名前を引けない"}
            continue
        q = f"{term(names[a])} AND {term(names[b])} AND {CEREVISIAE}"
        n, ids = P.esearch(q)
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
        rows.append({"sc_source": a, "sc_target": b, "sp_pairs": ";".join(sorted({f"{r['sp_source']}→{r['sp_target']}" for r in recs})),
                     "sp_type": recs[0]["sp_type"], "sp_effect": recs[0]["sp_effect"], "sc_level": recs[0]["sc_level"],
                     "count": c["count"], "pmids": ";".join(c["pmids"]), "query": c["query"]})
    rows.sort(key=lambda r: (-r["count"], r["sc_source"], r["sc_target"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["sc_source"], delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    zero = [r for r in rows if r["count"] == 0]
    print(f"検索済み {len(rows)}: 1 件以上 {sum(1 for r in rows if r['count'] > 0)}、0 件 {len(zero)}、名前を引けない "
          f"{sum(1 for r in rows if r['count'] < 0)} → {OUT.relative_to(ROOT)}")
    if args.write_not_found and zero:
        new = not NOT_FOUND.exists()
        with open(NOT_FOUND, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(COLUMNS)
            today = date.today().isoformat()
            for r in zero:
                for rec in pairs[(r["sc_source"], r["sc_target"])]:
                    w.writerow([r["sc_source"], r["sc_target"], rec["sp_source"], rec["sp_target"], today, "",
                                "事前検索で 0 件（tools/prescreen_sc.py、両方の名前と出芽酵母の絞り込み）"])
        print(f"0 件の組 {len(zero)} を {NOT_FOUND.relative_to(ROOT)} に加えた")


if __name__ == "__main__":
    main()
