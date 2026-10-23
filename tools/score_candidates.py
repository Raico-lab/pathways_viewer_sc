"""新規候補（分裂酵母で文献確認済み・出芽酵母では未報告の関係）に、出芽酵母の実測データの裏づけを付けて並べる。

    .venv/bin/python tools/score_candidates.py

入力: data/compare/relations.tsv の「分裂酵母のみ」の行（出芽酵母の組 sc_source → sc_target）。
裏づけ（どれも出芽酵母の公開データ。文献の記録ではない）:
- 破壊株の mRNA（Deleteome、data/expression.db の表 deletion。p < 0.05 かつ |log2| ≥ 0.5 だけが入っている）:
  上流を壊した株で下流の mRNA が変わるか。変わった向きが分裂酵母の作用と合うか（促進なら下がる、抑制なら上がる）
- 破壊株のリン酸化（Bodenmiller 2010、同じ表の phospho の株）: 上流（キナーゼ・ホスファターゼ）を壊した株で下流のリン酸化部位が変わるか
- 物理的な相互作用（BioGRID TAB3 の物理的な実験。raw_data/BIOGRID-ORGANISM-LATEST/）: 両者の物理的な相互作用の記録があるか。個別実験か網羅的か
- 公開データの関係（列 sc_level。B は個別実験の記録あり）
点数: 破壊株で作用と合う変化 3・合わない変化 1、リン酸化の変化 2、個別実験の物理的相互作用 2・網羅的なものだけ 1、sc_level B 1。
列 sc_search は出芽酵母側の探し方（事前検索で 0 件・読んで見つからず・否定）。「否定」は出芽酵母の論文に関係がないと書かれていた組で、
種差の候補として特に重い（実測の裏づけがあっても、出芽酵母では成り立たないと報告されている）。
出力: docs/compare/candidates_scored.tsv（点数の高い順）。実験の候補を選ぶための一覧で、点数は優先順位の目安。
"""
import csv
import sqlite3
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELATIONS = ROOT / "data" / "compare" / "relations.tsv"
EXPR = ROOT / "data" / "expression.db"
SC_DB = ROOT / "data" / "pathways.db"
BIOGRID = next(iter(sorted((ROOT / "raw_data" / "BIOGRID-ORGANISM-LATEST").glob("*Saccharomyces_cerevisiae*tab3.txt"))), None)
OUT = ROOT / "docs" / "compare" / "candidates_scored.tsv"


def physical_pairs(names: dict[str, str]) -> dict[frozenset, dict]:
    out: dict[frozenset, dict] = {}
    if BIOGRID is None:
        return out
    with open(BIOGRID, encoding="utf-8") as f:
        next(f)
        for line in f:
            c = line.rstrip("\n").split("\t")
            if c[12] != "physical" or c[15] != "559292" or c[16] != "559292":
                continue
            a = names.get(c[7].upper()) or names.get(c[5].upper())
            b = names.get(c[8].upper()) or names.get(c[6].upper())
            if not a or not b or a == b:
                continue
            g = out.setdefault(frozenset((a, b)), {"systems": set(), "low": False, "n": 0})
            g["systems"].add(c[11])
            g["low"] = g["low"] or c[17].startswith("Low")
            g["n"] += 1
    return out


def main() -> None:
    sc = sqlite3.connect(SC_DB)
    names = {g.upper(): g for (g,) in sc.execute("select gene_name from proteins")}
    names.update({s.upper(): g for g, s in sc.execute("select gene_name, standard_name from proteins")})
    orf = {g: s for g, s in sc.execute("select gene_name, standard_name from proteins")}
    ex = sqlite3.connect(EXPR)
    gid = {o.upper(): i for i, o in ex.execute("select id, orf from genes")}
    strains = defaultdict(list)   # 遺伝子の id → [(株の id, 種類)]
    for sid, g, kind in ex.execute("select id, gene_id, kind from strains"):
        strains[g].append((sid, kind))
    measured = {(k, g) for k, g in ex.execute("select kind, gene_id from deletion_measured")}
    phys = physical_pairs(names)
    # 出芽酵母側でどう探したか（docs/curation/pairs_not_found.csv）: 事前検索で 0 件／読んで見つからず／否定（関係がないと書かれていた）
    searched: dict[tuple[str, str], str] = {}
    with open(ROOT / "docs" / "curation" / "pairs_not_found.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = (r["sc_source"], r["sc_target"])
            note = r.get("note", "")
            kind = "否定" if "否定" in note else "事前検索で 0 件" if "事前検索" in note else "読んで見つからず"
            if searched.get(k) != "否定":
                searched[k] = kind
    rows = []
    with open(RELATIONS, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["分類"] != "分裂酵母のみ":
                continue
            a, b = r["sc_source"], r["sc_target"]
            ga, gb = gid.get((orf.get(a) or "").upper()), gid.get((orf.get(b) or "").upper())
            mrna, phospho, notes = "", "", []
            score = 0
            for sid, kind in strains.get(ga, []):
                if kind == "mrna" and gb is not None:
                    v = ex.execute("select value, pval from deletion where strain_id=? and gene_id=?", (sid, gb)).fetchone()
                    if v:
                        want = {"activate": -1, "inhibit": 1}.get(r["sp_effect"], 0)
                        agree = want and (v[0] > 0) == (want > 0)
                        mrna = f"{v[0]:+.2f}（p={v[1]:.1e}）" + ("・作用と合う" if agree else "・作用と合わない" if want else "")
                        score += 3 if agree else 1
                    elif ("mrna", gb) in measured:
                        mrna = "変化なし"
                if kind == "phospho" and gb is not None:
                    vs = ex.execute("select site, value from deletion where strain_id=? and gene_id=?", (sid, gb)).fetchall()
                    if vs:
                        phospho = "・".join(f"{s}{v:+.2f}" for s, v in vs[:4])
                        score += 2
            p = phys.get(frozenset((a, b)))
            physical = ""
            if p:
                physical = ("個別実験あり: " if p["low"] else "網羅的のみ: ") + "・".join(sorted(p["systems"]))[:120]
                score += 2 if p["low"] else 1
            if r["sc_level"] == "B":
                score += 1
            rows.append({"score": score, "sc_search": searched.get((a, b), ""), "sc_source": a, "sc_target": b, "sp_source": r["sp_source"], "sp_target": r["sp_target"],
                         "sp_type": r["sp_type"], "sp_effect": r["sp_effect"], "sc_level": r["sc_level"],
                         "deletion_mrna": mrna, "deletion_phospho": phospho, "biogrid_physical": physical,
                         "sp_evidence": r["sp_evidence"][:300]})
    rows.sort(key=lambda r: (-r["score"], r["sc_source"], r["sc_target"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    c = Counter(r["score"] for r in rows)
    print(f"新規候補 {len(rows)} 組 → {OUT.relative_to(ROOT)}")
    print("点数の分布:", dict(sorted(c.items(), reverse=True)))
    print("破壊株の mRNA で変化あり", sum(1 for r in rows if r["deletion_mrna"] and r["deletion_mrna"] != "変化なし"),
          "・うち作用と合う", sum(1 for r in rows if "合う" in r["deletion_mrna"] and "合わない" not in r["deletion_mrna"]),
          "／リン酸化で変化あり", sum(1 for r in rows if r["deletion_phospho"]),
          "／物理的相互作用あり", sum(1 for r in rows if r["biogrid_physical"]))


if __name__ == "__main__":
    main()
