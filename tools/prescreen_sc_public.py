"""出芽酵母版の掘り下げ: 公開データに個別実験の記録はあるが文献で確認していない組を、PubMed で事前検索する。

    .venv/bin/python tools/prescreen_sc_public.py --set sig      （転写制御以外と、YEASTRACT+ 以外の転写制御。約 1,700 組）
    .venv/bin/python tools/prescreen_sc_public.py --set yeastract（YEASTRACT+ だけの転写制御。約 5 万組。時間がかかる）
    .venv/bin/python tools/prescreen_sc_public.py --set c        （網羅的な実験だけ（確度 C）の組。約 3,900 組）

対象は data/pathways.db の関係のうち、確度 B（個別実験の公開データ）で、同じ組にも逆向きの組にも確度 A（文献で確認）のないもの。
検索式は tools/prescreen_sc.py と同じ（両方の名前・別名・系統名と出芽酵母の絞り込み）。
結果は docs/curation/sc_public_prescreen_<set>.tsv（組・種類・作用・件数・上位 20 本の PMID）と、
キャッシュ docs/curation/sc_public_prescreen_cache.json（両方の set で共有）。
件数 0 の組は文献で確かめられないが、公開データの記録は残す（記録の誤りとはみなさない）。
"""
import argparse
import csv
import json
import sqlite3
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import prescreen_pairs as P  # noqa: E402
import prescreen_sc as S  # noqa: E402
from pathways_app import confidence  # noqa: E402

CACHE = ROOT / "docs" / "curation" / "sc_public_prescreen_cache.json"


def targets(which: str) -> list[dict]:
    con = sqlite3.connect(ROOT / "data" / "pathways.db")
    g = dict(con.execute("select id, gene_name from proteins"))
    pairs: dict = defaultdict(list)
    for a, b, t, e, ev in con.execute("select source_id, target_id, interaction_type, effect, evidence from interactions"):
        pairs[(g[a], g[b])].append({"type": t, "effect": e or "", "level": confidence.level(ev), "evidence": ev or ""})
    lit = {k for k, v in pairs.items() if any(r["level"] == "A" for r in v)}
    lit |= {(b, a) for a, b in lit}
    out = []
    for (a, b), recs in pairs.items():
        if (a, b) in lit:
            continue
        if which == "c":
            if any(r["level"] in ("A", "B") for r in recs):
                continue
            best = [r for r in recs if r["level"] == "C"]
            if not best:
                continue
            r = best[0]
            out.append({"source": a, "target": b, "type": r["type"], "effect": r["effect"], "evidence": r["evidence"][:300]})
            continue
        best = [r for r in recs if r["level"] == "B"]
        if not best:
            continue
        tx = all(r["type"] == "transcription" for r in recs)
        only_yeastract = tx and all("YEASTRACT" in r["evidence"] for r in recs)
        if (which == "yeastract") != only_yeastract:
            continue
        r = best[0]
        out.append({"source": a, "target": b, "type": r["type"], "effect": r["effect"], "evidence": r["evidence"][:300]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=("sig", "yeastract", "c"), required=True)
    ap.add_argument("--workers", type=int, default=4, help="同時に送る検索の数（API キーの上限 1 秒 10 回に収まる数）")
    args = ap.parse_args()
    names = S.sgd_names()
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    rows = targets(args.set)
    todo = [r for r in rows if f"{r['source']}|{r['target']}" not in cache]
    print(f"対象 {len(rows)} 組、検索する組 {len(todo)}")
    def search(r: dict) -> tuple[str, dict]:
        a, b = r["source"], r["target"]
        if a not in names or b not in names:
            return f"{a}|{b}", {"count": -1, "pmids": []}
        n, ids = P.esearch(f"{S.term(names[a])} AND {S.term(names[b])} AND {S.CEREVISIAE}")
        return f"{a}|{b}", {"count": n, "pmids": ids}

    with ThreadPoolExecutor(args.workers) as pool:
        for i, (key, hit) in enumerate(pool.map(search, todo), 1):
            cache[key] = hit
            if i % 500 == 0:
                CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
                print(f"  {i} / {len(todo)}", flush=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    for r in rows:
        c = cache.get(f"{r['source']}|{r['target']}", {})
        r["count"], r["pmids"] = c.get("count", ""), ";".join(c.get("pmids", []))
    rows.sort(key=lambda r: -(r["count"] if isinstance(r["count"], int) else -1))
    out = ROOT / "docs" / "curation" / f"sc_public_prescreen_{args.set}.tsv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["source", "target", "type", "effect", "count", "pmids", "evidence"], delimiter="\t",
                           lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"1 件以上 {sum(1 for r in rows if isinstance(r['count'], int) and r['count'] > 0)}・0 件 "
          f"{sum(1 for r in rows if r['count'] == 0)} → {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
