"""分裂酵母（Schizosaccharomyces pombe）の公開データから同梱用 DB (data/sp/pathways.db) を作る。

    .venv/bin/python tools/import_sp.py        （tools/import_sources.py --species sp と同じ）

出芽酵母版（tools/import_sources.py）と同じ考え方で、同じ関数を使い回す。計画は docs/POMBE_PLAN.md。

取り込む内容（元データは raw_data/sp/）:
- PomBase gene_IDs_names_products.tsv: タンパク質をつくる遺伝子の系統名・遺伝子名・産物の説明・別名（遺伝子テーブルと
                                      data/sp/protein_names.csv）
- BioGRID（分裂酵母 TAB3）           : 酵素活性（Biochemical Activity）だけ。出芽酵母版と同じ
- PomBase の GO 注釈（has_input）     : 相手の分かる分子機能・生物学的過程。キナーゼ → 基質（リン酸化）、転写因子 → 標的（転写制御。
                                      DNA 結合だけなら作用不明、活性化因子・抑制因子なら向きつき）、GAP・GEF（抑制・促進）など。
                                      用語は raw_data/GO/go-basic.obo の is_a でたどって分類する。
                                      ほかの種からの類推（ISO・ISS・IBA・IEA）は使わない（分裂酵母だけの記録にするため）
- UniProt（分裂酵母の確認済み）       : 活性の調節の文と修飾された残基の「by X」。出芽酵母版と同じ
- sample_data/sp/literature/*.csv     : 文献で確認した関係。いちばん優先（出芽酵母版と同じ形式）
- Complex Portal（284812.tsv）        : 複合体 → data/sp/complex_portal.tsv とカテゴリ
- PomBase macromolecular_complex_annotation.tsv: GO の細胞構成要素としての複合体 → カテゴリ（出典「PomBase 複合体」）

分裂酵母にないもの: YEASTRACT+ 相当の転写制御の一括データ、Deleteome 相当の破壊株の発現、BioGRID PTM の分裂酵母分は 4 行だけ
（ユビキチン化。キナーゼ・ホスファターゼの記録なし）、パラログ（全ゲノム重複がない）。
出典の食い違いは docs/sp_source_conflicts.tsv に出す。
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from pathways_app import species  # noqa: E402
SP = species.select("sp")   # 以降に読み込む部品（complex_groups など）が data/sp/ を見るように、先に決める

import pandas as pd  # noqa: E402

import import_sources as base  # noqa: E402
from go_obo import GO  # noqa: E402
from pathways_app.db import Database, csv_io  # noqa: E402
from pathways_app.db.models import Category, CategoryMember, Protein  # noqa: E402
from sqlalchemy import select  # noqa: E402

RAW = ROOT / "raw_data" / "sp"
DATA = ROOT / "data" / "sp"
LITERATURE = ROOT / "sample_data" / "sp" / "literature"
CONFLICT_REPORT = ROOT / "docs" / "sp_source_conflicts.tsv"
POMBASE = RAW / "POMBASE"
GENES = POMBASE / "gene_IDs_names_products.tsv"
GAF = POMBASE / "gene_ontology_annotation.gaf.tsv"
COMPLEX_ANNOTATION = POMBASE / "macromolecular_complex_annotation.tsv"
COMPLEX_PORTAL = RAW / "COMPLEX_PORTAL" / "284812.tsv"
COMPLEX_PORTAL_OUT = DATA / "complex_portal.tsv"
PROTEIN_NAMES_OUT = DATA / "protein_names.csv"
UNIPROT = RAW / "UNIPROT"
UNIPROT_PATTERN = "uniprot_pombe_*.tsv"
# UniProt の文に出る、遺伝子名でない呼び名 → 触媒サブユニット（分裂酵母）
UNIPROT_ENZYME_ALIASES = {"PKA": ("pka1",), "TORC1": ("tor2",), "TORC2": ("tor1",), "CK2": ("cka1",), "CDK1": ("cdc2",),
                          "CK1": ("hhp1", "hhp2"), "PKC": ("pck1", "pck2"), "AMPK": ("ssp2",), "SAPK": ("sty1",)}
# 類推の証拠コード（ほかの種の知識が入るので使わない）と、網羅的な実験のコード
INFERRED_CODES = {"ISO", "ISS", "ISA", "ISM", "IBA", "IEA", "IKR", "IRD"}
HIGH_THROUGHPUT_CODES = {"HDA", "HMP", "HEP", "HGI", "HTP"}
POMBASE_COMPLEX_SOURCE = "PomBase 複合体"

# GO の用語（自身か is_a の上位）→ 関係の種類と作用。上から順に当てる（GAP は「酵素活性化因子」の下にもあるので先に）
GO_RULES = [
    ("GO:0005096", "inhibition", "inhibit"),        # GTPase activator activity（GAP。GTPase の働きを止める）
    ("GO:0005092", "inhibition", "inhibit"),        # GDP-dissociation inhibitor activity
    ("GO:0005085", "activation", "activate"),       # guanyl-nucleotide exchange factor activity（GEF）
    ("GO:0004672", "phosphorylation", "none"),      # protein kinase activity
    ("GO:0004721", "dephosphorylation", "none"),    # phosphoprotein phosphatase activity
    ("GO:0101005", "deubiquitination", "none"),     # deubiquitinase activity
    ("GO:0019784", "deneddylation", "none"),        # deNEDDylase activity
    ("GO:0016929", "desumoylation", "none"),        # deSUMOylase activity
    ("GO:0061665", "sumoylation", "none"),          # SUMO ligase activity
    ("GO:0019788", "neddylation", "none"),          # NEDD8 transferase activity
    ("GO:0004842", "ubiquitination", "none"),       # ubiquitin-protein transferase activity
    ("GO:0008276", "methylation", "none"),          # protein methyltransferase activity
    ("GO:0032451", "demethylation", "none"),        # demethylase activity
    ("GO:0061733", "acetylation", "none"),          # peptide-lysine-N-acetyltransferase activity
    ("GO:0033558", "deacetylation", "none"),        # protein lysine deacetylase activity
    ("GO:0008233", "proteolysis", "none"),          # peptidase activity
    ("GO:0001228", "transcription", "activate"),    # DNA-binding transcription activator activity, RNA polymerase II-specific
    ("GO:0001227", "transcription", "inhibit"),     # DNA-binding transcription repressor activity, RNA polymerase II-specific
    ("GO:0003700", "transcription", "none"),        # DNA-binding transcription factor activity
    ("GO:0000976", "transcription", "none"),        # transcription cis-regulatory region binding（結合だけ）
    ("GO:0008494", "activation", "activate"),       # translation activator activity
    ("GO:0030371", "inhibition", "inhibit"),        # translation repressor activity
    ("GO:0140311", "inhibition", "inhibit"),        # protein sequestering activity
    ("GO:0004857", "inhibition", "inhibit"),        # enzyme inhibitor activity
    ("GO:0008047", "activation", "activate"),       # enzyme activator activity
    ("GO:0140678", "inhibition", "inhibit"),        # molecular function inhibitor activity
    ("GO:0140677", "activation", "activate"),       # molecular function activator activity
    ("GO:0060090", "binding", "none"),              # molecular adaptor activity
    ("GO:0140378", "binding", "none"),              # protein complex scaffold activity
    ("GO:0140142", "localization", "none"),         # nucleocytoplasmic carrier activity
    ("GO:0140597", "localization", "none"),         # protein carrier activity
    ("GO:0044183", "other", "none"),                # protein folding chaperone
    ("GO:0140713", "other", "none"),                # histone chaperone activity
    # 生物学的過程
    ("GO:0045944", "transcription", "activate"),    # positive regulation of transcription by RNA polymerase II
    ("GO:0000122", "transcription", "inhibit"),     # negative regulation of transcription by RNA polymerase II
    ("GO:0045893", "transcription", "activate"),    # positive regulation of DNA-templated transcription
    ("GO:0045892", "transcription", "inhibit"),     # negative regulation of DNA-templated transcription
    ("GO:0043161", "proteolysis", "none"),          # proteasome-mediated ubiquitin-dependent protein catabolic process
    ("GO:0031145", "proteolysis", "none"),          # anaphase-promoting complex-dependent catabolic process
    ("GO:0006511", "proteolysis", "none"),          # ubiquitin-dependent protein catabolic process
    ("GO:0032436", "proteolysis", "none"),          # positive regulation of proteasomal ubiquitin-dependent protein catabolic process
    ("GO:1905786", "proteolysis", "none"),          # positive regulation of anaphase-promoting complex-dependent catabolic process
    ("GO:0046827", "localization", "activate"),     # positive regulation of protein export from nucleus
    ("GO:0042307", "localization", "activate"),     # positive regulation of protein import into nucleus
    ("GO:0120113", "localization", "none"),         # cytoplasm to vacuole targeting by the NVT pathway
    # 2026-10-20 に足した分子機能（分類していなかった用語の見直し）
    ("GO:0015035", "enzymatic", "none"),            # protein-disulfide reductase activity
    ("GO:0061656", "sumoylation", "none"),          # SUMO conjugating enzyme activity
    ("GO:0004660", "prenylation", "none"),          # protein farnesyltransferase activity
    ("GO:0019706", "other", "none"),                # protein-cysteine S-palmitoyltransferase activity
]


def load_pombase_genes(path: Path) -> tuple[pd.DataFrame, dict[str, str], list[tuple[str, str]]]:
    """PomBase の遺伝子一覧 → (遺伝子テーブル, 名前（大文字）→ 遺伝子名, 別名の一覧)。タンパク質をつくる遺伝子だけ。
    名前のない遺伝子は系統名を遺伝子名にする。別名は、正式名・系統名と重ならないものだけ引けるようにする。"""
    table = pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False)
    coding = table[table["gene_type"] == "protein coding gene"].copy()
    coding["gene_name"] = coding["gene_name"].where(coding["gene_name"] != "", coding["gene_systematic_id"])
    proteins = pd.DataFrame({
        "gene_name": coding["gene_name"],
        "standard_name": coding["gene_systematic_id"],
        "complex_category": "",
        "protein_properties": coding["gene_type"],
        "description": coding["gene_product"],
        "basal_activity": "",
    }).drop_duplicates("gene_name").reset_index(drop=True)
    name_to_gene = {g.upper(): g for g in proteins["gene_name"]}
    name_to_gene.update({s.upper(): g for s, g in zip(proteins["standard_name"], proteins["gene_name"])})
    synonyms, clashes = [], Counter()
    for g, syn in zip(coding["gene_name"], coding["synonyms"]):
        for s in (x.strip() for x in syn.split(",")):
            if s:
                synonyms.append((s, g))
                clashes[s.upper()] += 1
    for s, g in synonyms:
        if s.upper() not in name_to_gene and clashes[s.upper()] == 1:   # 2 つの遺伝子で同じ別名のものは引かない
            name_to_gene[s.upper()] = g
    # UniProt の番号でも引けるようにする（Complex Portal の構成要素）
    name_to_gene.update({u.upper(): g for u, g in zip(coding["external_id"], coding["gene_name"]) if u})
    return proteins, name_to_gene, synonyms


def write_protein_names(synonyms: list[tuple[str, str]], proteins: pd.DataFrame) -> None:
    """PomBase の別名を data/sp/protein_names.csv（name,gene,note）に書く。文献の照合（tools/verify_literature.py）が引く。"""
    DATA.mkdir(parents=True, exist_ok=True)
    rows = [(s, g, "PomBase の別名") for s, g in synonyms if s.upper() != g.upper()]
    manual = ROOT / "sample_data" / "sp" / "protein_names.csv"   # 手で足した名前（PCNA → pcn1、histone H3 → hht1 など）
    if manual.exists():
        table = pd.read_csv(manual, dtype=str, keep_default_na=False)
        rows = [tuple(r) for r in table[["name", "gene", "note"]].itertuples(index=False)] + rows
    pd.DataFrame(rows, columns=["name", "gene", "note"]).to_csv(PROTEIN_NAMES_OUT, index=False)
    print(f"別名: {len(rows)} 件 → {PROTEIN_NAMES_OUT.relative_to(ROOT)}")


def load_pombase_go(path: Path, name_to_gene: dict[str, str], go: GO) -> tuple[list, Counter]:
    """PomBase の GO 注釈（GAF）から、相手（has_input）の分かる記録を関係にする。
    返り値: ([(上流, 下流, 種類, 作用, 根拠)], 使わなかった用語の件数)。同じ組・種類・作用は 1 本にまとめ、根拠欄に用語・証拠コード・PMID を書く。"""
    groups: dict[tuple[str, str, str, str], dict] = {}
    skipped: Counter = Counter()
    inferred = no_target = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("!"):
                continue
            r = line.rstrip("\n").split("\t")
            if len(r) < 16 or "has_input" not in r[15] or "NOT" in r[3]:
                continue
            if r[6] in INFERRED_CODES:
                inferred += 1
                continue
            src = name_to_gene.get(r[1].upper())
            targets = [name_to_gene.get(x.upper()) for x in re.findall(r"has_input\(PomBase:([^)]+)\)", r[15])]
            targets = [t for t in targets if t and t != src]
            if not src or not targets:
                no_target += 1
                continue
            term = go.resolve(r[4])
            ancestors = go.ancestors(term)
            rule = next(((kind, effect) for root, kind, effect in GO_RULES if root in ancestors), None)
            if rule is None:
                skipped[f"{term} {go.name(term)}"] += 1
                continue
            kind, effect = rule
            pmid = r[5].split("PMID:")[-1] if "PMID:" in r[5] else ""
            for t in targets:
                g = groups.setdefault((src, t, kind, effect), {"terms": {}, "codes": set(), "pmids": [], "refs": set()})
                g["terms"][term] = go.name(term)
                g["codes"].add(r[6])
                if pmid and pmid not in g["pmids"]:
                    g["pmids"].append(pmid)
                elif not pmid:
                    g["refs"].add(r[5])
    out = []
    for (a, b, kind, effect), g in groups.items():
        terms = "・".join(f"{name}（{term}）" for term, name in list(g["terms"].items())[:3])
        low = bool(g["codes"] - HIGH_THROUGHPUT_CODES)
        ids = g["pmids"]
        shown = ", ".join(ids[:base.MAX_PMIDS]) + (f" ほか {len(ids) - base.MAX_PMIDS} 報" if len(ids) > base.MAX_PMIDS else "")
        ev = f"PomBase GO 注釈: {terms}; 証拠コード: {'・'.join(sorted(g['codes']))}"
        ev += f"; PMID: {shown}" if shown else f"; 出典: {'・'.join(sorted(g['refs']))}"
        ev += f"; 実験の規模: {'個別実験あり' if low else '網羅的な実験だけ'}"
        out.append((a, b, kind, effect, ev))
    kinds = Counter(k for _, _, k, _, _ in out)
    print(f"PomBase GO（has_input）: 関係 {len(out)} 本（{', '.join(f'{k} {n}' for k, n in kinds.most_common())}）。"
          f"類推の記録は使わず {inferred} 行、遺伝子を特定できず {no_target} 行、分類できない用語 {sum(skipped.values())} 行")
    return out, skipped


def write_complex_portal(name_to_gene: dict[str, str]) -> None:
    """Complex Portal の分裂酵母の複合体を、構成要素（UniProt の番号）を遺伝子名に直して data/sp/complex_portal.tsv に書く。"""
    if not COMPLEX_PORTAL.exists():
        return
    table = pd.read_csv(COMPLEX_PORTAL, sep="\t", dtype=str, keep_default_na=False)
    rows = []
    for r in table.itertuples(index=False):
        members = sorted({name_to_gene[ac] for ac in (m.split("(")[0].split("-")[0].upper() for m in str(r[4]).split("|"))
                          if ac in name_to_gene})
        if members:
            rows.append([r[0], r[1], ";".join(members), " ".join(str(r[9]).split())])
    pd.DataFrame(rows, columns=["complex_ac", "name", "genes", "description"]).to_csv(COMPLEX_PORTAL_OUT, sep="\t", index=False)
    print(f"Complex Portal: 分裂酵母の複合体 {len(rows)} 件 → {COMPLEX_PORTAL_OUT.relative_to(ROOT)}")


def add_pombase_complex_categories(db: Database, name_to_gene: dict[str, str]) -> int:
    """PomBase の複合体の注釈（GO の細胞構成要素）をカテゴリとして入れる（出典「PomBase 複合体」、ref は GO の番号）。
    Complex Portal と名前が重なるときは末尾に GO の番号を付ける。1 つの遺伝子しかない複合体は入れない。"""
    if not COMPLEX_ANNOTATION.exists():
        return 0
    table = pd.read_csv(COMPLEX_ANNOTATION, sep="\t", dtype=str, keep_default_na=False)
    members: dict[tuple[str, str], set[str]] = {}
    for r in table.itertuples(index=False):
        g = name_to_gene.get(r.systematic_id.upper())
        if g:
            members.setdefault((r.complex_term_id, r.GO_term_name), set()).add(g)
    with db.session() as s, s.begin():
        for cat in s.scalars(select(Category).where(Category.source == POMBASE_COMPLEX_SOURCE)):
            s.delete(cat)
        s.flush()
        taken = {c.name for c in s.scalars(select(Category))}
        ids = {p.gene_name.upper(): p.id for p in s.scalars(select(Protein))}
        added = 0
        for (term, name), genes in sorted(members.items(), key=lambda kv: kv[0][1]):
            if len(genes) < 2:
                continue
            label = name if name not in taken else f"{name} ({term})"
            taken.add(label)
            cat = Category(name=label, is_complex=True, color=base.PORTAL_COLOR, source=POMBASE_COMPLEX_SOURCE, ref=term,
                           description=f"PomBase の GO 注釈（細胞構成要素 {term}）で、この複合体の構成要素とされる遺伝子")
            s.add(cat)
            s.flush()
            s.add_all(CategoryMember(category_id=cat.id, protein_id=ids[g.upper()]) for g in sorted(genes))
            added += 1
    return added


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=DATA / "pathways.db")
    args = parser.parse_args(argv)

    biogrid = next(iter(sorted(RAW.glob(f"**/BIOGRID-ORGANISM-{SP.biogrid_organism}-*.tab3.txt"))), None)
    if biogrid is None:
        sys.exit("分裂酵母の BioGRID ファイルが見つかりません（raw_data/sp/BIOGRID/ に置いてください）")
    proteins, name_to_gene, synonyms = load_pombase_genes(GENES)
    print(f"PomBase: タンパク質をつくる遺伝子 {len(proteins)} 個（名前つき {sum(1 for g, s in zip(proteins['gene_name'], proteins['standard_name']) if g != s)}）")
    write_protein_names(synonyms, proteins)

    report: list[list[str]] = []
    empty = pd.DataFrame(columns=csv_io.INTERACTION_COLUMNS, dtype=object)
    literature = base.load_literature(LITERATURE, name_to_gene) if LITERATURE.exists() else empty.copy()
    curated_i = literature.astype(object)
    if len(literature):
        print(f"文献で確認した関係: {len(literature)} 本（sample_data/sp/literature/）")
        report += base.literature_problems(LITERATURE, name_to_gene)
    enzymatic = base.load_biogrid_enzymatic(biogrid, name_to_gene, taxon=SP.taxon)
    biogrid_all = enzymatic.copy()
    curated_pairs = {(r["source_protein"].upper(), r["target_protein"].upper(), base.kind_class(r["interaction_type"]))
                     for _, r in curated_i.iterrows()}
    rejected = base.load_rejected(LITERATURE, name_to_gene) if LITERATURE.exists() else {}
    for (a, b, k), why in rejected.items():
        report.append(["文献で誤りと確認", a, b, "転写制御" if k == "tx" else "転写制御以外", "取り込まない", why])
    curated_pairs |= set(rejected)
    keep = [(a.upper(), b.upper(), base.kind_class(t)) not in curated_pairs
            for a, b, t in zip(enzymatic["source_protein"], enzymatic["target_protein"], enzymatic["interaction_type"])]
    print(f"  うち文献で確認した関係と重なる {len(keep) - sum(keep)} 組は文献を優先")
    enzymatic = enzymatic[keep].reset_index(drop=True)

    public = base.public_records(biogrid_all, empty)
    curated_i = base.annotate_curated(curated_i, public, report) if len(curated_i) else curated_i
    taken = curated_pairs
    flags = base.load_flags(LITERATURE, name_to_gene) if LITERATURE.exists() else {}
    flagged = base.apply_flags([enzymatic], flags, report, last=False) if flags else set()

    go = GO()
    go_records, skipped = load_pombase_go(GAF, name_to_gene, go)
    go_rows = base.apply_sgd_go([enzymatic], go_records, taken, report, label="PomBase の GO")
    for term, n in skipped.most_common():
        report.append(["GO の用語を分類していない", "", "", "", "", f"{term}（has_input つき {n} 行）"])
    uniprot_rows = empty.copy()
    if UNIPROT.exists():
        uniprot_records, uniprot_mods = base.load_uniprot(UNIPROT, name_to_gene, pattern=UNIPROT_PATTERN,
                                                          aliases=UNIPROT_ENZYME_ALIASES)
        uniprot_mods = base.merge_ptm(pd.concat([enzymatic, go_rows], ignore_index=True), uniprot_mods, taken)
        uniprot_rows = pd.concat([uniprot_mods, base.apply_sgd_go([enzymatic, go_rows], uniprot_records, taken, report,
                                                                  label="UniProt")], ignore_index=True)
    if flags:
        base.apply_flags([go_rows, uniprot_rows], {k: v for k, v in flags.items() if k not in flagged}, report, done=flagged)

    base.write_report(report, CONFLICT_REPORT)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.unlink(missing_ok=True)
    db = Database(str(args.out))
    print("遺伝子:", csv_io.import_proteins(db, proteins, False).summary())
    if len(curated_i):
        print("文献で確認した関係:", csv_io.import_interactions(db, curated_i, False).summary())
    print("BioGRID の関係:", csv_io.import_interactions(db, enzymatic, False).summary())
    if len(go_rows):
        print("PomBase の GO の関係:", csv_io.import_interactions(db, go_rows, False).summary())
    if len(uniprot_rows):
        print("UniProt の関係:", csv_io.import_interactions(db, uniprot_rows, False).summary())
    if LITERATURE.exists() and len(curated_i):
        base.apply_details(db, name_to_gene, report, folder=LITERATURE)
    write_complex_portal(name_to_gene)
    print("Complex Portal の複合体（カテゴリ）:", base.add_complex_portal_categories(db, COMPLEX_PORTAL_OUT))
    print("PomBase の複合体（カテゴリ）:", add_pombase_complex_categories(db, name_to_gene))
    print("複合体の色分け:", base.color_complexes(db))
    base.write_report(report, CONFLICT_REPORT)
    db.engine.dispose()
    print(f"作成しました: {args.out}")


if __name__ == "__main__":
    main()
