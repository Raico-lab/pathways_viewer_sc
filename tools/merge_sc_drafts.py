"""出芽酵母側の確認（分裂酵母にだけ文献のある関係のオルソログ対）の下書きを、出芽酵母版の文献の CSV に入れる。

    .venv/bin/python tools/merge_sc_drafts.py <下書きのフォルダ> --round 1 --verify 照合.tsv [--drive 退避先]

- <フォルダ>/sc_part*/sc_part*.csv を読み、照合で「両方の遺伝子に言及」か「（引用は本文）」の PMID が 1 本もない行と、
  酵母の論文でない PMID を含む行を落とす。evidence（論文の一文）は空にする（リポジトリに引用を入れない）
- 出力は sample_data/literature/verified_sc_from_sp<N>.csv（出芽酵母版の 21 列。取り込みは tools/import_sources.py）
- sc_not_found_part*.csv は docs/curation/pairs_not_found.csv（出芽酵母側の「探して見つからない」記録）に足す
"""
import argparse
import csv
import shutil
import sqlite3
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COLUMNS = ["source_protein", "target_protein", "interaction_type", "effect", "direct", "condition", "pmids", "evidence", "confidence",
           "status", "note", "verified_on", "verified_note", "partner", "site", "evidence_kind", "necessity", "redundant_with",
           "strength", "layer", "timing"]
NF_COLUMNS = ["sc_source", "sc_target", "sp_source", "sp_target", "searched_on", "read_pmids", "note"]
NOT_FOUND = ROOT / "docs" / "curation" / "pairs_not_found.csv"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--verify", type=Path, required=True)
    ap.add_argument("--drive", type=Path, default=None)
    args = ap.parse_args()
    con = sqlite3.connect(ROOT / "data" / "pathways.db")
    names = {g.upper(): g for (g,) in con.execute("select gene_name from proteins")}
    names.update({s.upper(): g for g, s in con.execute("select gene_name, standard_name from proteins")})
    verdicts: dict = {}
    with open(args.verify, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            verdicts.setdefault((r["file"], r["source"], r["target"], r["type"]), []).append((r["判定"], r["酵母の論文"]))
    rows, seen, dropped = [], set(), []
    for path in sorted(args.folder.glob("sc_part*/sc_part*.csv")):
        if path.name.startswith("sc_not_found"):
            continue
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                src, tgt, typ = (r.get("source_protein") or "").strip(), (r.get("target_protein") or "").strip(), (r.get("interaction_type") or "").strip()
                vs = verdicts.get((path.name, src, tgt, typ), [])
                ok = any("両方" in v or "（引用は本文）" in v for v, _ in vs) and all(y != "no" for _, y in vs)
                a, b = names.get(src.upper()), names.get(tgt.upper())
                if not ok or not a or not b or not (r.get("pmids") or "").strip():
                    dropped.append((path.name, src, tgt, " / ".join(f"{v}（酵母 {y}）" for v, y in vs) or "照合なし・遺伝子なし"))
                    continue
                key = (a, b, typ.lower())
                if key in seen:
                    continue
                seen.add(key)
                out = {c: (r.get(c) or "").strip() for c in COLUMNS}
                out.update(source_protein=a, target_protein=b, evidence="")
                out["note"] = ("分裂酵母の関係のオルソログ対を出芽酵母の論文で確かめた（2026-10-23）。" + out["note"]).strip()
                rows.append(out)
        if args.drive:
            args.drive.mkdir(parents=True, exist_ok=True)
            for extra in path.parent.glob("sc_*"):
                if extra.is_file():
                    shutil.copy2(extra, args.drive / extra.name)
    out_path = ROOT / "sample_data" / "literature" / f"verified_sc_from_sp{args.round}.csv"
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    existing = {}
    if NOT_FOUND.exists():
        with open(NOT_FOUND, encoding="utf-8") as f:
            existing = {tuple(r[c] for c in NF_COLUMNS[:4]): r for r in csv.DictReader(f)}
    added = 0
    for path in sorted(args.folder.glob("sc_part*/sc_not_found_part*.csv")):
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                k = tuple((r.get(c) or "").strip() for c in NF_COLUMNS[:4])
                if k[0] and k not in existing:
                    existing[k] = {c: (r.get(c) or "").strip() for c in NF_COLUMNS}
                    added += 1
    with open(NOT_FOUND, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=NF_COLUMNS)
        w.writeheader()
        w.writerows(existing.values())
    print(f"関係 {len(rows)} 行 → {out_path.relative_to(ROOT)}（status: {dict(Counter(r['status'] for r in rows))}）")
    print(f"見つからなかった組 {added} を追加（合計 {len(existing)}）→ {NOT_FOUND.relative_to(ROOT)}")
    for d in dropped:
        print("  落とした:", d)


if __name__ == "__main__":
    main()
