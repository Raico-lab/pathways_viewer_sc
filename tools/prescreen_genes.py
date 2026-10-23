"""一次調査の前に、遺伝子ごとに分裂酵母の論文の件数を PubMed で数える。

    .venv/bin/python tools/prescreen_genes.py [--write-not-found]

対象は docs/curation/sp/gene_worklist.tsv のまだの遺伝子。検索式は
  (遺伝子名[tiab] OR 別名[tiab] OR 系統名[All Fields]) AND 分裂酵母の絞り込み
（名前は tools/prescreen_pairs.py と同じ。ほかの遺伝子の正式名と重なる別名は使わない）。
結果は docs/curation/sp/genes_prescreen.tsv（件数と上位 20 本の PMID）。件数 0 の遺伝子は --write-not-found のとき
docs/curation/sp/genes_not_found.csv に「事前検索で論文 0 件」として加える（担当が読んで探した記録とは note で区別する）。
検索の結果は docs/curation/sp/genes_prescreen_cache.json に残す。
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

WORKLIST = ROOT / "docs" / "curation" / "sp" / "gene_worklist.tsv"
NOT_FOUND = ROOT / "docs" / "curation" / "sp" / "genes_not_found.csv"
OUT = ROOT / "docs" / "curation" / "sp" / "genes_prescreen.tsv"
CACHE = ROOT / "docs" / "curation" / "sp" / "genes_prescreen_cache.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-not-found", action="store_true")
    args = ap.parse_args()
    names = P.gene_names()
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    rows = list(csv.DictReader(open(WORKLIST, encoding="utf-8"), delimiter="\t"))
    todo = [r["gene"] for r in rows if r["gene"] not in cache]
    print(f"まだの遺伝子 {len(rows)}、検索する遺伝子 {len(todo)}")
    for i, g in enumerate(todo, 1):
        if g not in names:
            cache[g] = {"count": -1, "pmids": [], "query": "名前を引けない"}
            continue
        q = f"{P.term(names[g])} AND {P.POMBE}"
        n, ids = P.esearch(q)
        cache[g] = {"count": n, "pmids": ids, "query": q}
        if i % 200 == 0:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            print(f"  {i} / {len(todo)}")
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    out = []
    for r in rows:
        c = cache.get(r["gene"], {})
        out.append({"gene": r["gene"], "standard_name": r["standard_name"], "区分": r["区分"], "count": c.get("count", ""),
                    "pmids": ";".join(c.get("pmids", [])), "query": c.get("query", "")})
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(out)
    zero = [r for r in out if r["count"] == 0]
    print(f"論文 1 件以上 {sum(1 for r in out if isinstance(r['count'], int) and r['count'] > 0)}・0 件 {len(zero)} → {OUT.relative_to(ROOT)}")
    if args.write_not_found and zero:
        with open(NOT_FOUND, "a", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            for r in zero:
                w.writerow([r["gene"], date.today().isoformat(), "", "事前検索で論文 0 件（tools/prescreen_genes.py、名前・別名・系統名と分裂酵母の絞り込み）"])
        print(f"0 件の遺伝子 {len(zero)} を {NOT_FOUND.relative_to(ROOT)} に加えた")


if __name__ == "__main__":
    main()
