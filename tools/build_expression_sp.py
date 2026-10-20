"""分裂酵母の条件ごとの発現の DB（data/sp/expression.db）を、PomBase の定性の発現記録から作る。

    .venv/bin/python tools/build_expression_sp.py

出芽酵母版（tools/build_expression.py）は SPELL の測定値（log2 比）を入れるが、分裂酵母には相当する一括データがないので、
PomBase の qualitative_gene_expression.tsv（文献から「条件 X で RNA が増えた・減った」を拾った記録。PMID つき）を使う。
値は増加 +1・減少 −1・変化なし 0 とし、present・absent・fluctuates の記録は使わない。RNA の記録だけ（タンパク質量と
リボソーム密度は使わない。画面の種類が mRNA とリン酸化だけのため）。
条件は GO の用語（extension の during(GO:…)）を data/sp/conditions.csv のキーに当てる（下の GO_CONDITIONS。is_a でたどる）。
当てられない用語は unassigned にし、作り終わりに一覧を出す。

表は出芽酵母版と同じ: genes（orf は系統名の大文字）・measures（1 行 = 1 論文 × 1 条件）・mrna（遺伝子 × 測定の値）・
summary（遺伝子 × 条件: 値の中央値、n、報告の内訳）・info。
"""
import csv
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from go_obo import GO  # noqa: E402

POMBASE = ROOT / "raw_data" / "sp" / "POMBASE"
GENES = POMBASE / "gene_IDs_names_products.tsv"
QUALITATIVE = POMBASE / "qualitative_gene_expression.tsv"
OUT = ROOT / "data" / "sp" / "expression.db"
VALUES = {"increased": 1.0, "decreased": -1.0, "unchanged": 0.0, "constant": 0.0}
# GO の用語（自身か is_a の上位）→ 条件のキー。上から順に当てる
GO_CONDITIONS = [
    ("GO:0036227", "carbon_starvation"),      # mitotic G2 cell cycle arrest in response to glucose starvation
    ("GO:0042149", "carbon_starvation"),      # cellular response to glucose starvation
    ("GO:0006995", "nitrogen_starvation"),    # cellular response to nitrogen starvation
    ("GO:0031142", "nitrogen_starvation"),    # induction of conjugation upon nitrogen starvation
    ("GO:0043562", "nitrogen_starvation"),    # cellular response to nitrogen levels
    ("GO:1903832", "amino_acid_starvation"),  # regulation of cellular response to amino acid starvation
    ("GO:0034198", "amino_acid_starvation"),  # cellular response to amino acid starvation
    ("GO:0016036", "phosphate_limitation"),   # cellular response to phosphate starvation
    ("GO:0010106", "iron_limitation"),        # cellular response to iron ion starvation
    ("GO:0035874", "copper_limitation"),      # cellular response to copper ion starvation
    ("GO:0010438", "sulfur_limitation"),      # cellular response to sulfur starvation
    ("GO:0034224", "zinc_limitation"),        # cellular response to zinc ion starvation
    ("GO:0009408", "heat"),                   # response to heat
    ("GO:0070417", "cold"),                   # cellular response to cold
    ("GO:0006970", "osmotic"),                # response to osmotic stress（塩ストレスを含む）
    ("GO:0006979", "oxidative"),              # response to oxidative stress（過酸化水素・メナジオンを含む）
    ("GO:0071500", "nitrosative"),            # cellular response to nitrosative stress
    ("GO:0071456", "hypoxia"),                # cellular response to hypoxia
    ("GO:0001666", "hypoxia"),                # response to hypoxia
    ("GO:0006974", "genotoxic"),              # DNA damage response
    ("GO:0072711", "genotoxic"),              # cellular response to hydroxyurea
    ("GO:0034644", "genotoxic"),              # cellular response to UV
    ("GO:0010038", "metal_stress"),           # response to metal ion（カドミウム・銅・鉄・亜鉛の添加）
    ("GO:0034976", "er"),                     # response to endoplasmic reticulum stress
    ("GO:0044838", "stationary"),             # cell quiescence
    ("GO:0072690", "unstressed"),             # single-celled organism vegetative growth phase
    ("GO:0000080", "g1"),                     # mitotic G1 phase
    ("GO:0000084", "s_phase"),                # mitotic S phase
    ("GO:0000085", "g2"),                     # mitotic G2 phase
    ("GO:0000087", "m_phase"),                # mitotic M phase
    ("GO:0000082", "g1"),                     # G1/S transition of mitotic cell cycle
    ("GO:0044843", "g1"),                     # cell cycle G1/S phase transition
    ("GO:0000088", "m_phase"),                # mitotic prophase
    ("GO:0044839", "g2"),                     # cell cycle G2/M phase transition
    ("GO:0000090", "mitotic_exit"),           # mitotic anaphase
    ("GO:0000093", "mitotic_exit"),           # mitotic telophase
    ("GO:0000281", "mitotic_exit"),           # mitotic cytokinesis
    ("GO:0000917", "mitotic_exit"),           # division septum assembly
    ("GO:0000278", "cell_cycle_sync"),        # mitotic cell cycle
    ("GO:0098763", "cell_cycle_sync"),        # mitotic cell cycle phase
    ("GO:0000747", "mating"),                 # conjugation with cellular fusion
    ("GO:0071444", "mating"),                 # cellular response to pheromone
    ("GO:0051321", "sporulation"),            # meiotic cell cycle（減数分裂 I・II・減数分裂期の S 期を含む）
    ("GO:0043935", "sporulation"),            # sexual sporulation resulting in formation of a cellular spore
    ("GO:0030435", "sporulation"),            # sporulation resulting in formation of a cellular spore
    ("GO:0006279", "sporulation"),            # premeiotic DNA replication
    ("GO:0051327", "sporulation"),            # meiotic M phase
    ("GO:0051332", "sporulation"),            # meiotic S phase
    ("GO:0051328", "sporulation"),            # meiotic interphase
    ("GO:0051330", "sporulation"),            # meiotic G1 phase
    ("GO:0098762", "sporulation"),            # meiotic cell cycle phase（減数分裂 I・II の時期を含む）
    ("GO:0007127", "sporulation"),            # meiosis I
    ("GO:0007135", "sporulation"),            # meiosis II
    ("GO:0034293", "sporulation"),            # sexual sporulation
    ("GO:0043934", "sporulation"),            # sporulation
    ("GO:0071479", "genotoxic"),              # cellular response to ionizing radiation
    ("GO:0010446", "alkaline"),               # response to alkaline pH
    ("GO:0035967", "er"),                     # cellular response to topologically incorrect protein
    ("GO:0042221", "drug"),                   # response to chemical（上のどれにも当たらないもの）
]


def main() -> None:
    go = GO()
    genes = {}
    with open(GENES, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["gene_type"] == "protein coding gene":
                genes[r["gene_systematic_id"]] = r["gene_name"] or r["gene_systematic_id"]
    conditions = {}
    with open(ROOT / "data" / "sp" / "conditions.csv", encoding="utf-8") as f:
        conditions = {r["key"]: r["label"] for r in csv.DictReader(f)}

    def condition_of(term: str) -> str:
        anc = go.ancestors(go.resolve(term))
        return next((key for root, key in GO_CONDITIONS if root in anc), "unassigned")

    measures: dict[tuple[str, str, str], dict] = {}   # (pmid, term, evidence) → {gene: value}
    unassigned: Counter = Counter()
    skipped: Counter = Counter()
    with open(QUALITATIVE, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["type"] != "RNA" or r["gene_systematic_id"] not in genes:
                skipped[r["type"] if r["type"] != "RNA" else "遺伝子がタンパク質をつくらない"] += 1
                continue
            value = VALUES.get(r["qualifier"])
            if value is None:
                skipped[r["qualifier"]] += 1
                continue
            terms = re.findall(r"during\((GO:\d+)\)", r["extension"]) or [""]
            pmid = r["reference"].replace("PMID:", "")
            for term in terms:
                key = condition_of(term) if term else "unassigned"
                if key == "unassigned":
                    unassigned[f"{term} {go.name(term)}"] += 1
                m = measures.setdefault((pmid, term, r["evidence"]), {"key": key, "values": {}})
                m["values"][r["gene_systematic_id"]] = value
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.unlink(missing_ok=True)
    con = sqlite3.connect(OUT)
    con.executescript("""
    CREATE TABLE genes (id INTEGER PRIMARY KEY, orf TEXT UNIQUE, name TEXT);
    CREATE TABLE measures (id INTEGER PRIMARY KEY, kind TEXT, conditions TEXT, label TEXT, source TEXT, pmid TEXT,
                           detail TEXT, rp_mean REAL, flag TEXT DEFAULT '');
    CREATE TABLE mrna (gene_id INTEGER, measure_id INTEGER, value REAL, PRIMARY KEY (gene_id, measure_id)) WITHOUT ROWID;
    CREATE TABLE summary (kind TEXT, condition TEXT, gene_id INTEGER, value REAL, n INTEGER, detail TEXT,
                          PRIMARY KEY (kind, condition, gene_id)) WITHOUT ROWID;
    CREATE TABLE info (key TEXT PRIMARY KEY, value TEXT);
    -- 出芽酵母版と同じ表の形（画面が読むので空で置く。破壊株の表 strains は置かない: has_deletions が偽になる）
    CREATE TABLE phospho (gene_id INTEGER, measure_id INTEGER, site TEXT, value REAL, pval REAL, padj REAL,
                          PRIMARY KEY (gene_id, measure_id, site)) WITHOUT ROWID;
    CREATE TABLE protein (gene_id INTEGER, measure_id INTEGER, value REAL, pval REAL, padj REAL,
                          PRIMARY KEY (gene_id, measure_id)) WITHOUT ROWID;
    """)
    ids = {}
    for sysid, name in sorted(genes.items()):
        cur = con.execute("INSERT INTO genes (orf, name) VALUES (?, ?)", (sysid.upper(), name))
        ids[sysid] = cur.lastrowid
    per_condition: dict[tuple[str, str], list[float]] = defaultdict(list)
    for (pmid, term, evidence), m in sorted(measures.items(), key=lambda kv: (kv[1]["key"], kv[0])):
        label = f"{go.name(term) or '条件の記載なし'}（PomBase の定性の発現記録、{evidence}）"
        cur = con.execute("INSERT INTO measures (kind, conditions, label, source, pmid, detail, rp_mean) VALUES (?, ?, ?, ?, ?, ?, NULL)",
                          ("mrna", m["key"], label, "PomBase", pmid, f"GO {term}" if term else ""))
        mid = cur.lastrowid
        con.executemany("INSERT INTO mrna (gene_id, measure_id, value) VALUES (?, ?, ?)",
                        [(ids[g], mid, v) for g, v in m["values"].items()])
        for g, v in m["values"].items():
            per_condition[(m["key"], g)].append(v)
    for (key, g), vals in per_condition.items():
        up, down, flat = sum(v > 0 for v in vals), sum(v < 0 for v in vals), sum(v == 0 for v in vals)
        detail = "・".join(s for s in (f"増加 {up}" if up else "", f"減少 {down}" if down else "", f"変化なし {flat}" if flat else "") if s) + " の報告"
        con.execute("INSERT INTO summary (kind, condition, gene_id, value, n, detail) VALUES (?, ?, ?, ?, ?, ?)",
                    ("mrna", key, ids[g], statistics.median(vals), len(vals), detail))
    con.execute("INSERT INTO info VALUES ('built', ?)", (date.today().isoformat(),))
    con.execute("INSERT INTO info VALUES ('sources', 'PomBase qualitative gene expression (2026-10-01 release)')")
    con.execute("INSERT INTO info VALUES ('mrna', ?)", (str(len(measures)),))
    con.execute("INSERT INTO info VALUES ('scale', '定性（増加 +1・減少 -1・変化なし 0）')")
    con.commit()
    by_key = Counter(m["key"] for m in measures.values())
    print(f"測定（論文 × 条件）{len(measures)} 件、遺伝子 × 条件 {len(per_condition)} 件 → {OUT.relative_to(ROOT)}")
    print("条件ごとの測定数:", ", ".join(f"{conditions.get(k, k)} {n}" for k, n in by_key.most_common()))
    print("使わなかった記録:", dict(skipped))
    if unassigned:
        print("条件に当てられなかった用語（unassigned）:")
        for t, n in unassigned.most_common(25):
            print(f"  {n}\t{t}")
    con.close()


if __name__ == "__main__":
    main()
