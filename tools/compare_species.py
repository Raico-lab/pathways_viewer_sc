"""出芽酵母（sc）と分裂酵母（sp）の DB を、PomBase のオルソログ対応で突き合わせる（docs/POMBE_PLAN.md の 6）。

    .venv/bin/python tools/compare_species.py

作るもの:
- data/compare/orthologs.tsv : オルソログ対応（PomBase の pombe_cerevisiae_orthologs.txt）。sp の遺伝子ごとに sc の遺伝子を 1 行ずつ。
                               型は 1:1・1:多（sp 1 つに sc が複数）・多:1・多:多。融合（sc の 2 つの遺伝子が sp の 1 つに当たる）は note に書く
- data/compare/relations.tsv : 文献で確認した関係（確度 A）を相手の種のオルソログ対に写し、相手の種の記録と並べる。
                               分類は「両種で確認」「両種で確認（向きが逆）」「出芽酵母のみ」「分裂酵母のみ」「向きが食い違う」「未調査」。
                               「向きが逆」は、相手の種では上流と下流を入れ替えた組が文献で確認済みのもの。
                               「のみ」は相手の種で探して見つからなかった記録（docs/curation/sp/pairs_not_found.csv、
                               docs/curation/pairs_not_found.csv）があるときだけ。記録がなければ「未調査」
- docs/compare/candidates.tsv: 新規候補。「分裂酵母のみ」と「未調査（sp に文献あり）」のうち、出芽酵母側の一括データに同じ組の記録が
                               あるものを上に（後押しの強さ: BioGRID の個別実験 > 網羅的 > なし）。研究室で出芽酵母を使って実験で確かめる候補
- docs/compare/summary.md    : 件数のまとめ
"""
import csv
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pathways_app import confidence  # noqa: E402

ORTHOLOGS = ROOT / "raw_data" / "sp" / "POMBASE" / "pombe_cerevisiae_orthologs.txt"
DB = {"sc": ROOT / "data" / "pathways.db", "sp": ROOT / "data" / "sp" / "pathways.db"}
NOT_FOUND = {"sc": ROOT / "docs" / "curation" / "pairs_not_found.csv", "sp": ROOT / "docs" / "curation" / "sp" / "pairs_not_found.csv"}
OUT = ROOT / "data" / "compare"
DOCS = ROOT / "docs" / "compare"
OTHER = {"sc": "sp", "sp": "sc"}
LABEL = {"sc": "出芽酵母", "sp": "分裂酵母"}


def load_db(code: str) -> tuple[dict[str, str], dict[str, str], dict[tuple[str, str], list[dict]]]:
    """(系統名 → 遺伝子名, 遺伝子名 → 系統名, (上流, 下流) → [関係])。"""
    con = sqlite3.connect(DB[code])
    genes = {s: g for g, s in con.execute("select gene_name, standard_name from proteins")}
    names = {g: s for s, g in genes.items()}
    by_id = dict(con.execute("select id, gene_name from proteins"))
    rels: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for a, b, t, e, ev in con.execute("select source_id, target_id, interaction_type, effect, evidence from interactions"):
        rels[(by_id[a], by_id[b])].append({"type": t, "effect": e or "", "level": confidence.level(ev), "evidence": ev or ""})
    con.close()
    return genes, names, rels


def load_orthologs(sp_genes: dict[str, str], sc_genes: dict[str, str]) -> list[dict]:
    pairs = []
    for line in ORTHOLOGS.read_text(encoding="utf-8").splitlines():
        c = line.split("\t")
        if len(c) < 2 or c[0].startswith("#"):
            continue
        sp_sys, sc_field = c[0].strip(), c[1].strip()
        if sc_field in ("", "NONE"):
            continue
        for token in sc_field.split("|"):
            parts = [p for p in re.split(r"\+", token) if p]
            fusion = len(parts) > 1
            for part in parts:
                sc_sys = re.sub(r"\([NC]\)$", "", part).strip()
                pairs.append({"sp_systematic": sp_sys, "sp_gene": sp_genes.get(sp_sys, ""),
                              "sc_systematic": sc_sys, "sc_gene": sc_genes.get(sc_sys, ""),
                              "note": f"融合（{token}）" if fusion else ""})
    n_sc = Counter(p["sp_systematic"] for p in pairs)
    n_sp = Counter(p["sc_systematic"] for p in pairs)
    for p in pairs:
        many_sc, many_sp = n_sc[p["sp_systematic"]] > 1, n_sp[p["sc_systematic"]] > 1
        p["type"] = "1:1" if not many_sc and not many_sp else "1:多" if many_sc and not many_sp else "多:1" if many_sp and not many_sc else "多:多"
    return pairs


def write_tsv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_not_found(code: str) -> set[tuple[str, str]]:
    """相手の種（code）で探して見つからなかったオルソログ対（code の遺伝子名の組）。"""
    path = NOT_FOUND[code]
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {(r[f"{code}_source"].strip(), r[f"{code}_target"].strip()) for r in csv.DictReader(f)
                if r.get(f"{code}_source", "").strip()}


# TOR は種で名前が逆（出芽酵母の TORC1 の触媒は TOR1・TOR2、TORC2 は TOR2。分裂酵母の TORC1 は tor2、TORC2 は tor1）。
# PomBase の対応は多:多なので、複合体に合わせて写す。根拠欄に TORC1／TORC2 とあればそれに従う
def tor_filter(code: str, gene: str, partners: list[str], evidence: str) -> list[str]:
    ev = evidence or ""
    if code == "sc" and gene in ("TOR1", "TOR2"):
        if gene == "TOR1" or ("TORC1" in ev and "TORC2" not in ev):
            want = {"tor2"}
        else:
            want = {"tor1"}
        return [p for p in partners if p in want]
    if code == "sp" and gene in ("tor1", "tor2"):
        want = {"TOR1", "TOR2"} if gene == "tor2" else {"TOR2"}
        return [p for p in partners if p in want]
    return partners


def best(records: list[dict]) -> dict | None:
    """同じ組の関係のうち、いちばん確かなもの（確度 A が最優先）。"""
    return min(records, key=lambda r: confidence.ORDER.index(r["level"])) if records else None


def effect_of(r: dict) -> str:
    from pathways_app.db.vocab import resolve_effect
    return resolve_effect(r["type"], r["effect"] or None)


def main() -> None:
    sc_genes, sc_names, sc_rels = load_db("sc")
    sp_genes, sp_names, sp_rels = load_db("sp")
    pairs = load_orthologs(sp_genes, sc_genes)
    write_tsv(OUT / "orthologs.tsv", pairs, ["sp_systematic", "sp_gene", "sc_systematic", "sc_gene", "type", "note"])
    counts = Counter(p["type"] for p in pairs)
    print(f"オルソログ対 {len(pairs)}（{', '.join(f'{k} {n}' for k, n in sorted(counts.items()))}）: "
          f"sp {len({p['sp_systematic'] for p in pairs})} 遺伝子・sc {len({p['sc_systematic'] for p in pairs})} 遺伝子")
    to_other = {"sp": defaultdict(list), "sc": defaultdict(list)}
    for p in pairs:
        if p["sp_gene"] and p["sc_gene"]:
            to_other["sp"][p["sp_gene"]].append(p["sc_gene"])
            to_other["sc"][p["sc_gene"]].append(p["sp_gene"])
    rels = {"sc": sc_rels, "sp": sp_rels}
    not_found = {"sc": load_not_found("sc"), "sp": load_not_found("sp")}

    rows = []
    seen = set()
    for code in ("sc", "sp"):
        other = OTHER[code]
        for (a, b), records in rels[code].items():
            mine = best(records)
            if mine is None or mine["level"] != "A":
                continue
            for a2 in tor_filter(code, a, to_other[code].get(a, []), mine["evidence"]):
                for b2 in tor_filter(code, b, to_other[code].get(b, []), mine["evidence"]):
                    if a2 == b2:
                        continue
                    key = (code, a, b, a2, b2) if code == "sc" else (other, a2, b2, a, b)
                    sc_pair, sp_pair = ((a, b), (a2, b2)) if code == "sc" else ((a2, b2), (a, b))
                    if (sc_pair, sp_pair) in seen:
                        continue
                    seen.add((sc_pair, sp_pair))
                    sc_best, sp_best = best(sc_rels.get(sc_pair, [])), best(sp_rels.get(sp_pair, []))
                    sc_a = sc_best is not None and sc_best["level"] == "A"
                    sp_a = sp_best is not None and sp_best["level"] == "A"
                    if sc_a and sp_a:
                        cls = "向きが食い違う" if {effect_of(sc_best), effect_of(sp_best)} == {"activate", "inhibit"} else "両種で確認"
                    elif sc_a:
                        rev = best(sp_rels.get((sp_pair[1], sp_pair[0]), []))
                        if rev is not None and rev["level"] == "A":   # 相手の種では逆向きで文献確認済み
                            cls = "両種で確認（向きが逆）"
                        else:
                            cls = "出芽酵母のみ" if sp_pair in not_found["sp"] else "未調査"
                    else:
                        rev = best(sc_rels.get((sc_pair[1], sc_pair[0]), []))
                        if rev is not None and rev["level"] == "A":
                            cls = "両種で確認（向きが逆）"
                        else:
                            cls = "分裂酵母のみ" if sc_pair in not_found["sc"] else "未調査"
                    rows.append({
                        "sc_source": sc_pair[0], "sc_target": sc_pair[1], "sp_source": sp_pair[0], "sp_target": sp_pair[1],
                        "文献あり": LABEL[code] if not (sc_a and sp_a) else "両種",
                        "分類": cls,
                        "sc_type": sc_best["type"] if sc_best else "", "sc_effect": effect_of(sc_best) if sc_best else "",
                        "sc_level": sc_best["level"] if sc_best else "",
                        "sp_type": sp_best["type"] if sp_best else "", "sp_effect": effect_of(sp_best) if sp_best else "",
                        "sp_level": sp_best["level"] if sp_best else "",
                        "sc_evidence": (sc_best["evidence"] if sc_best else "")[:300],
                        "sp_evidence": (sp_best["evidence"] if sp_best else "")[:300],
                    })
    rows.sort(key=lambda r: (r["分類"], r["sc_source"], r["sc_target"], r["sp_source"], r["sp_target"]))
    columns = ["分類", "文献あり", "sc_source", "sc_target", "sp_source", "sp_target", "sc_type", "sc_effect", "sc_level",
               "sp_type", "sp_effect", "sp_level", "sc_evidence", "sp_evidence"]
    write_tsv(OUT / "relations.tsv", rows, columns)
    by_cls = Counter(r["分類"] for r in rows)
    print(f"オルソログ対に写した関係 {len(rows)} 組: " + ", ".join(f"{k} {n}" for k, n in sorted(by_cls.items())))

    # 新規候補（出芽酵母で実験する）: 分裂酵母に文献があり、出芽酵母に文献がない組。出芽酵母側の一括データの記録で後押しの強さを付ける
    strength = {"B": 0, "C": 1, "D": 2, "U": 3, "": 4}
    cands = [dict(r, 後押し={"B": "個別実験の記録", "C": "網羅的な記録", "D": "推定の記録", "U": "記録あり", "": "記録なし"}[r["sc_level"]])
             for r in rows if r["文献あり"] == "分裂酵母" and r["分類"] in ("分裂酵母のみ", "未調査")]
    cands.sort(key=lambda r: (strength[r["sc_level"]], r["分類"] != "分裂酵母のみ", r["sp_source"], r["sp_target"]))
    write_tsv(DOCS / "candidates.tsv", cands, ["後押し", "分類"] + columns[2:])
    # 出芽酵母にだけ文献のある組（分裂酵母の二次調査の一覧）
    todo = [r for r in rows if r["文献あり"] == "出芽酵母" and r["分類"] == "未調査"]
    write_tsv(DOCS / "sp_secondary_worklist.tsv", todo, columns)
    gene_cov = {}
    for code, (genes, rl) in (("sc", (sc_genes, sc_rels)), ("sp", (sp_genes, sp_rels))):
        lit = {g for (a, b), rs in rl.items() for g in (a, b) if any(r["level"] == "A" for r in rs)}
        gene_cov[code] = (len(genes), len(lit), len({g for (a, b), rs in rl.items() for g in (a, b)}))
    DOCS.mkdir(parents=True, exist_ok=True)
    lines = ["# 種間比較のまとめ", "", f"`tools/compare_species.py` が作る。元は `data/compare/relations.tsv`。", "",
             "| 種 | 遺伝子 | 関係を持つ遺伝子 | 文献で確認した関係を持つ遺伝子 |", "|---|---|---|---|"]
    for code in ("sc", "sp"):
        n, lit, any_ = gene_cov[code]
        lines.append(f"| {LABEL[code]} | {n} | {any_}（{any_ / n:.1%}） | {lit}（{lit / n:.1%}） |")
    lines += ["", f"オルソログ対 {len(pairs)}: " + "、".join(f"{k} {n}" for k, n in sorted(counts.items())), "",
              "| 分類 | 組 |", "|---|---|"] + [f"| {k} | {n} |" for k, n in sorted(by_cls.items())]
    lines += ["", f"新規候補（分裂酵母に文献あり・出芽酵母に文献なし）: {len(cands)} 組（`docs/compare/candidates.tsv`）",
              f"分裂酵母の二次調査の一覧（出芽酵母に文献あり・分裂酵母は未調査）: {len(todo)} 組（`docs/compare/sp_secondary_worklist.tsv`）"]
    (DOCS / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"→ {OUT.relative_to(ROOT)}/、{DOCS.relative_to(ROOT)}/summary.md")


if __name__ == "__main__":
    main()
