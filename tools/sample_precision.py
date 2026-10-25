"""精度評価のために、文献で確認した関係を無作為に抜き出して判定用の表を作る。

    .venv/bin/python tools/sample_precision.py [--n 200] [--seed 20261026]

両種の文献の CSV（sample_data/literature/・sample_data/sp/literature/）から、取り込まれる行（status が reject 以外）を
種ごとに n 行ずつ抜き出す。判定する人は PMID の論文を読み、列 judge_* に記入する。
出力: docs/curation/precision_eval_sc.tsv・docs/curation/precision_eval_sp.tsv
（evidence の列は公開の決まりで空にしているので、判定は論文を直接読む）
"""
import argparse
import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETS = {"sc": ROOT / "sample_data" / "literature", "sp": ROOT / "sample_data" / "sp" / "literature"}
KEEP = ["source_protein", "target_protein", "interaction_type", "effect", "direct", "condition", "pmids", "status", "confidence", "file"]
JUDGE = ["judge_relation（関係が論文に書かれているか: yes/no/partial）", "judge_direction（向き: ok/reversed）",
         "judge_type（種類: ok/wrong）", "judge_effect（作用: ok/wrong/none が妥当）", "judge_note"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261026)
    args = ap.parse_args()
    for sp, folder in SETS.items():
        rows = []
        for path in sorted(folder.glob("*.csv")):
            with open(path, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if (r.get("status") or "") == "reject" or not (r.get("pmids") or "").strip():
                        continue
                    r["file"] = path.name
                    rows.append(r)
        sample = random.Random(args.seed).sample(rows, min(args.n, len(rows)))
        out = ROOT / "docs" / "curation" / f"precision_eval_{sp}.tsv"
        with open(out, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["no"] + KEEP + JUDGE)
            for i, r in enumerate(sample, 1):
                w.writerow([i] + [(r.get(k) or "").strip() for k in KEEP] + [""] * len(JUDGE))
        print(f"{sp}: 行 {len(rows)} から {len(sample)} 行 → {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
