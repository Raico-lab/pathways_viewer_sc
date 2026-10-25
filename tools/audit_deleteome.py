"""YEASTRACT+ の転写制御の記録を、破壊株の発現データ（Deleteome、Kemmeren et al. 2014）と照らし合わせる。

    .venv/bin/python tools/audit_deleteome.py

文献の記録の有無で組を分け、転写因子の破壊株で標的の mRNA が変わる割合と、その向きが記録の作用と合う割合を比べる。
- 記録の作用は YEASTRACT+ の元の向き（根拠欄の「TF acting as activator / inhibitor」）を使う。DB の effect は
  Deleteome や IDEA で向きを付け直していることがあり、それを使うと照合が循環するため
- 変化は data/expression.db の表 deletion（p < 0.05 かつ |log2| ≥ 0.5）。測定されていない標的は数えない
- 比較の基準は、破壊株のある転写因子と測定された遺伝子の組のうち、DB に関係の記録がない組から無作為に選んだもの
出力: 標準出力と docs/compare/deleteome_audit.tsv
"""
import csv
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pathways_app import confidence  # noqa: E402

SC_DB = ROOT / "data" / "pathways.db"
EXPR = ROOT / "data" / "expression.db"
PRESCREEN = ROOT / "docs" / "curation" / "sc_public_prescreen_yeastract.tsv"
NOT_FOUND = ROOT / "docs" / "curation" / "sc_public_not_found.csv"
LITERATURE = ROOT / "sample_data" / "literature"
OUT = ROOT / "docs" / "compare" / "deleteome_audit.tsv"


def main() -> None:
    sc = sqlite3.connect(SC_DB)
    g = dict(sc.execute("select id, gene_name from proteins"))
    orf = dict(sc.execute("select gene_name, standard_name from proteins"))
    yeastract, literature, lit_effect = {}, set(), {}
    for a, b, t, e, ev in sc.execute("select source_id, target_id, interaction_type, effect, evidence from interactions"):
        ev = ev or ""
        pair = (g[a], g[b])
        if confidence.level(ev) == "A":
            literature.add(pair)
            if t == "transcription" and e in ("activate", "inhibit"):
                lit_effect[pair] = 1 if e == "activate" else -1
        if t == "transcription" and "YEASTRACT+" in ev:
            d = 1 if "TF acting as activator" in ev else -1 if "TF acting as inhibitor" in ev else 0
            if d or pair not in yeastract:   # 同じ組に根拠欄が複数あるときは向きのあるものを採る
                yeastract[pair] = d
    any_record = {(g[a], g[b]) for a, b in sc.execute("select source_id, target_id from interactions")}
    rejected = set()
    for path in LITERATURE.glob("*.csv"):
        with open(path, encoding="utf-8") as f:
            rejected |= {(r["source_protein"], r["target_protein"]) for r in csv.DictReader(f) if (r.get("status") or "") == "reject"}
    no_paper, read_not_found = set(), set()
    with open(PRESCREEN, encoding="utf-8") as f:
        no_paper = {(r["source"], r["target"]) for r in csv.DictReader(f, delimiter="\t") if r["count"] == "0"}
    with open(NOT_FOUND, encoding="utf-8") as f:
        read_not_found = {(r["source"], r["target"]) for r in csv.DictReader(f)}

    ex = sqlite3.connect(EXPR)
    gid = {o.upper(): i for i, o in ex.execute("select id, orf from genes")}
    strain = {gene: sid for sid, gene, kind in ex.execute("select id, gene_id, kind from strains") if kind == "mrna"}
    measured = {gene for kind, gene in ex.execute("select kind, gene_id from deletion_measured") if kind == "mrna"}
    changed = {(s, gene): v for s, gene, v in ex.execute("select strain_id, gene_id, value from deletion")}

    def test(pair) -> tuple[bool, float | None]:
        """(照合できるか, 変化の log2。変化なしは None)。"""
        a, b = (gid.get((orf.get(x) or "").upper()) for x in pair)
        if a not in strain or b not in measured:
            return False, None
        return True, changed.get((strain[a], b))

    groups = {
        "文献で確認した転写制御（YEASTRACT+ にも記録）": [p for p in yeastract if p in literature and p not in rejected],
        "YEASTRACT+ のみ・論文を読んで見つからず": [p for p in yeastract if p in read_not_found and p not in literature],
        "YEASTRACT+ のみ・両遺伝子名の論文なし": [p for p in yeastract if p in no_paper and p not in literature],
        # 誤りと分かった組は DB に取り込まないので、文献の CSV から直接とる（向きは数えない）
        "文献で誤りと分かった組": sorted(rejected),
    }
    tfs = sorted({p[0] for p in yeastract if gid.get((orf.get(p[0]) or "").upper()) in strain})
    genes = sorted(n for n in orf if gid.get((orf.get(n) or "").upper()) in measured)
    random.seed(0)
    background = set()
    while len(background) < 20000:
        p = (random.choice(tfs), random.choice(genes))
        if p[0] != p[1] and p not in any_record:
            background.add(p)
    groups["基準: 記録のない転写因子と遺伝子の組（無作為）"] = sorted(background)

    rows = []
    for name, pairs in groups.items():
        # 向き: 文献の組は文献の作用、それ以外は YEASTRACT+ の元の作用
        direction = lit_effect if name.startswith("文献で確認") else yeastract
        testable = []
        for p in pairs:
            ok, v = test(p)
            if ok:
                testable.append((direction.get(p, 0), v))
        n = len(testable)
        hit = [(d, v) for d, v in testable if v is not None]
        directed = [(d, v) for d, v in hit if d]
        agree = [1 for d, v in directed if (v < 0) == (d > 0)]
        rows.append({"group": name, "pairs": len(pairs), "testable": n, "changed": len(hit),
                     "changed_rate": f"{len(hit) / n:.1%}" if n else "",
                     "directed_changed": len(directed), "direction_agree": len(agree),
                     "agree_rate": f"{len(agree) / len(directed):.1%}" if directed else ""})
    base = next(r for r in rows if r["group"].startswith("基準"))
    base_rate = base["changed"] / base["testable"]
    for r in rows:
        r["fold_over_background"] = f"{(r['changed'] / r['testable']) / base_rate:.1f}" if r["testable"] else ""
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['group']}: 組 {r['pairs']}・照合できる組 {r['testable']}・破壊株で変化 {r['changed']}（{r['changed_rate']}、基準の {r['fold_over_background']} 倍）"
              f"・向きのある変化 {r['directed_changed']} のうち記録と一致 {r['direction_agree']}（{r['agree_rate']}）")
    print(f"→ {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
