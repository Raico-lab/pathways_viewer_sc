"""出芽酵母版の掘り下げ（公開データの記録の文献確認）の下書きを、出芽酵母版の文献の CSV に入れる。

    .venv/bin/python tools/merge_sc_public.py <下書きのフォルダ> --round N --verify 照合.tsv [--drive 退避先]

- <フォルダ>/pub_part*/pub_part*.csv を読み、照合で通らない行（「両方の遺伝子に言及」か「（引用は本文）」の PMID がない、
  酵母の論文でない PMID がある）を落とす。evidence（論文の一文）は空にする
- 既に sample_data/literature/ の CSV にある組・種類は落とす
- 出力は sample_data/literature/verified_sc_deep<N>.csv。見つからない組は docs/curation/sc_public_not_found.csv に足す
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
NF = ROOT / "docs" / "curation" / "sc_public_not_found.csv"
NF_COLUMNS = ["source", "target", "searched_on", "read_pmids", "note"]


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
    with open(ROOT / "data" / "complex_groups.csv", encoding="utf-8") as f:
        names.update({r["label"].upper(): r["label"] for r in csv.DictReader(f)})
    existing = set()
    for p in (ROOT / "sample_data" / "literature").glob("*.csv"):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                existing.add(((r.get("source_protein") or "").upper(), (r.get("target_protein") or "").upper(),
                              (r.get("interaction_type") or "").lower()))
    verdicts: dict = {}
    with open(args.verify, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            verdicts.setdefault((r["file"], r["source"], r["target"], r["type"]), []).append((r["判定"], r["酵母の論文"]))
    rows, seen, dropped = [], set(), []
    for path in sorted(args.folder.glob("pub_part*/pub_part*.csv")):
        if "not_found" in path.name:
            continue
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                src, tgt, typ = (r.get("source_protein") or "").strip(), (r.get("target_protein") or "").strip(), (r.get("interaction_type") or "").strip()
                vs = verdicts.get((path.name, src, tgt, typ), [])
                ok = any("両方" in v or "（引用は本文）" in v for v, _ in vs) and all(y != "no" for _, y in vs)
                # reject（記録が誤り）の行は、論文が誤った相手の名を書かないので照合で遺伝子名が揃わない。
                # PMID が実在し出芽酵母の論文なら残す
                if (r.get("status") or "").strip() == "reject" and vs:
                    ok = all(v != "PMID なし" for v, _ in vs) and all(y != "no" for _, y in vs)
                a, b = names.get(src.upper()), names.get(tgt.upper())
                if not ok or not a or not b or not (r.get("pmids") or "").strip():
                    dropped.append((path.name, src, tgt, " / ".join(f"{v}（酵母 {y}）" for v, y in vs) or "照合なし・遺伝子なし"))
                    continue
                key = (a.upper(), b.upper(), typ.lower())
                if key in seen or key in existing:
                    continue
                seen.add(key)
                out = {c: (r.get(c) or "").strip() for c in COLUMNS}
                out.update(source_protein=a, target_protein=b, evidence="")
                rows.append(out)
        if args.drive:
            args.drive.mkdir(parents=True, exist_ok=True)
            for extra in path.parent.glob("pub_*"):
                if extra.is_file():
                    shutil.copy2(extra, args.drive / extra.name)
    out_path = ROOT / "sample_data" / "literature" / f"verified_sc_deep{args.round}.csv"
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    nf = {}
    if NF.exists():
        with open(NF, encoding="utf-8") as f:
            nf = {(r["source"], r["target"]): r for r in csv.DictReader(f)}
    added = 0
    for path in sorted(args.folder.glob("pub_part*/pub_not_found_part*.csv")):
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                k = ((r.get("source") or "").strip(), (r.get("target") or "").strip())
                if k[0] and k not in nf:
                    nf[k] = {c: (r.get(c) or "").strip() for c in NF_COLUMNS}
                    added += 1
    with open(NF, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=NF_COLUMNS)
        w.writeheader()
        w.writerows(nf.values())
    print(f"関係 {len(rows)} 行 → {out_path.relative_to(ROOT)}（status: {dict(Counter(r['status'] for r in rows))}）")
    print(f"見つからない組 {added} を追加（合計 {len(nf)}）→ {NF.relative_to(ROOT)}")
    print(f"落とした行 {len(dropped)}")
    for d in dropped[:40]:
        print("  落とした:", d)


if __name__ == "__main__":
    main()
