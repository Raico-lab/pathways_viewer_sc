"""分裂酵母の文献調査の下書き（部ごとの CSV）を 1 つにまとめて sample_data/sp/literature/ に入れる。

    .venv/bin/python tools/merge_sp_drafts.py <下書きのフォルダ> --round 1 [--parts "genes_part*"] [--verify 照合.tsv] [--drive <退避先>]

- genes_part*.csv を読み、status が空・PMID が空の行を落とし、同じ組（上流・下流・種類）の重複は先の行を残す
- 列 evidence（論文から写した一文）は空にする（リポジトリに引用を入れない決まり）。元の下書きは --drive のフォルダへ写す
- genes_not_found_part*.csv は docs/curation/sp/genes_not_found.csv に足す（同じ遺伝子はまとめる）
- 遺伝子名が DB にないものは報告して落とす
"""
import argparse
import csv
import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COLUMNS = ["source_protein", "target_protein", "interaction_type", "effect", "direct", "condition", "pmids", "evidence", "confidence",
           "status", "note", "verified_on", "verified_note", "partner", "site", "evidence_kind", "necessity", "redundant_with",
           "strength", "layer", "timing", "stage"]
DB = ROOT / "data" / "sp" / "pathways.db"
OUT_DIR = ROOT / "sample_data" / "sp" / "literature"
NOT_FOUND = ROOT / "docs" / "curation" / "sp" / "genes_not_found.csv"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--name", default=None, help="出力のファイル名（既定は verified_sp_round<N>.csv。二次調査は verified_sp_pairs<N>.csv など）")
    ap.add_argument("--drive", type=Path, default=None)
    ap.add_argument("--parts", default="genes_part*", help="部ごとのフォルダ名の形（例: r2_part*）")
    ap.add_argument("--verify", type=Path, default=None,
                    help="tools/verify_literature.py の結果（TSV）。組のどの PMID も「両方の遺伝子に言及」か「（引用は本文）」でない行と、"
                         "酵母の論文でない PMID を含む行は落とす")
    args = ap.parse_args()
    verdicts: dict[tuple[str, str, str, str], list[tuple[str, str]]] = {}
    if args.verify:
        with open(args.verify, encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                verdicts.setdefault((r["file"], r["source"], r["target"], r["type"]), []).append((r["判定"], r["酵母の論文"]))
    con = sqlite3.connect(DB)
    names = {g.upper(): g for (g,) in con.execute("select gene_name from proteins")}
    names.update({s.upper(): g for g, s in con.execute("select gene_name, standard_name from proteins")})
    synonyms = ROOT / "data" / "sp" / "protein_names.csv"   # PomBase の別名（rhp51 → rad51 など）。1 つの遺伝子に決まるものだけ
    if synonyms.exists():
        from collections import Counter
        with open(synonyms, encoding="utf-8") as f:
            syn = [(r["name"].strip().upper(), r["gene"].strip()) for r in csv.DictReader(f) if r.get("note") == "PomBase の別名"]
        count = Counter(n for n, _ in syn)
        for n, g in syn:
            if count[n] == 1 and n not in names and g.upper() in names:
                names[n] = names[g.upper()]
    complexes = ROOT / "data" / "sp" / "complex_groups.csv"   # 複合体の名前（TORC1 など）も相手に書ける（取り込みで構成遺伝子に広げる）
    if complexes.exists():
        with open(complexes, encoding="utf-8") as f:
            names.update({r["label"].strip().upper(): r["label"].strip() for r in csv.DictReader(f)})
    rows, seen, dropped = [], set(), []
    for path in sorted(args.folder.glob(f"{args.parts}/genes_part*.csv")) + sorted(args.folder.glob("genes_part*.csv")) + \
            sorted(args.folder.glob(f"{args.parts}/pairs_part*.csv")):
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                a, b = names.get((r.get("source_protein") or "").strip().upper()), names.get((r.get("target_protein") or "").strip().upper())
                pmids = (r.get("pmids") or "").strip()
                if verdicts:
                    vs = verdicts.get((path.name, (r.get("source_protein") or "").strip(), (r.get("target_protein") or "").strip(),
                                       (r.get("interaction_type") or "").strip()), [])
                    ok = any("両方" in v or "（引用は本文）" in v for v, _ in vs) and all(y != "no" for _, y in vs)
                    if not ok:
                        dropped.append((path.name, r.get("source_protein"), r.get("target_protein"),
                                        "照合: " + " / ".join(f"{v}（酵母 {y}）" for v, y in vs) if vs else "照合の結果がない"))
                        continue
                if not a or not b or not pmids or not (r.get("status") or "").strip():
                    dropped.append((path.name, r.get("source_protein"), r.get("target_protein"), "遺伝子が DB にない" if not (a and b) else "PMID か status が空"))
                    continue
                key = (a, b, (r.get("interaction_type") or "").strip().lower())
                if key in seen:
                    continue
                seen.add(key)
                out = {c: (r.get(c) or "").strip() for c in COLUMNS}
                out.update(source_protein=a, target_protein=b, evidence="", stage=out["stage"] or "primary")
                rows.append(out)
        if args.drive:
            args.drive.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, args.drive / path.name)
            for extra in list(path.parent.glob("genes_*")) + list(path.parent.glob("pairs_*")):
                if extra.is_file() and extra != path:
                    shutil.copy2(extra, args.drive / extra.name)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / (args.name or f"verified_sp_round{args.round}.csv")
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    # 見つからなかった遺伝子
    existing = {}
    if NOT_FOUND.exists():
        with open(NOT_FOUND, encoding="utf-8") as f:
            existing = {r["gene"]: r for r in csv.DictReader(f)}
    added = 0
    for path in sorted(args.folder.glob(f"{args.parts}/genes_not_found_part*.csv")) + sorted(args.folder.glob("genes_not_found_part*.csv")):
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                g = names.get((r.get("gene") or "").strip().upper())
                if g and g not in existing:
                    existing[g] = {"gene": g, "searched_on": r.get("searched_on", ""), "read_pmids": r.get("read_pmids", ""), "note": r.get("note", "")}
                    added += 1
    with open(NOT_FOUND, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["gene", "searched_on", "read_pmids", "note"])
        w.writeheader()
        w.writerows(existing.values())
    # 二次調査で見つからなかったオルソログ対
    pairs_path = ROOT / "docs" / "curation" / "sp" / "pairs_not_found.csv"
    pcols = ["sp_source", "sp_target", "sc_source", "sc_target", "searched_on", "read_pmids", "note"]
    pairs = {}
    if pairs_path.exists():
        with open(pairs_path, encoding="utf-8") as f:
            pairs = {(r["sp_source"], r["sp_target"], r["sc_source"], r["sc_target"]): r for r in csv.DictReader(f)}
    added_pairs = 0
    for path in sorted(args.folder.glob(f"{args.parts}/pairs_not_found_part*.csv")):
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                k = tuple((r.get(c) or "").strip() for c in pcols[:4])
                if k[0] and k not in pairs:
                    pairs[k] = {c: (r.get(c) or "").strip() for c in pcols}
                    added_pairs += 1
    if added_pairs or pairs:
        with open(pairs_path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=pcols); w.writeheader(); w.writerows(pairs.values())
        print(f"見つからなかったオルソログ対 {added_pairs} 組を追加（合計 {len(pairs)}）→ {pairs_path.relative_to(ROOT)}")
    from collections import Counter
    print(f"関係 {len(rows)} 行 → {out_path.relative_to(ROOT)}（status: {dict(Counter(r['status'] for r in rows))}）")
    print(f"見つからず {added} 遺伝子を追加（合計 {len(existing)}）→ {NOT_FOUND.relative_to(ROOT)}")
    for d in dropped:
        print("  落とした:", d)


if __name__ == "__main__":
    main()
