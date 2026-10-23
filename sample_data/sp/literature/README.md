# 文献で確認した関係（分裂酵母）

出芽酵母版（`sample_data/literature/README.md`）と同じ形式・同じ決まり。違いは次の点だけ。

- 遺伝子名は PomBase の遺伝子名（小文字。例: `tor2`、`sty1`）か系統名（`SPBC216.07c` など）。DB の名前は
  `sqlite3 data/sp/pathways.db "select gene_name from proteins where gene_name='名前'"` で確かめる
- 照合は `.venv/bin/python tools/verify_literature.py 下書き.csv --out 結果.tsv --species sp`
- 分裂酵母の論文だけを使う。PubMed の検索には種名を付ける（`"Schizosaccharomyces pombe"[MeSH Terms]` か `"fission yeast"[tiab]`）。
  出芽酵母と同じ名前で別の遺伝子があるので（cdc2、cdc25、tor1 など）、出芽酵母の論文の内容を書かない
- 調査の段階を列 `stage` に書く: `primary`（分裂酵母だけで探した一次調査）か `ortholog`（出芽酵母で確認済みの関係のオルソログ対を探した二次調査）。
  取り込みでは同じ重さで DB に入れ、根拠欄の印で区別する（docs/POMBE_PLAN.md の 5）
- 探して見つからなかった記録は `docs/curation/sp/genes_not_found.csv`（遺伝子ごと、一次調査）と
  `docs/curation/sp/pairs_not_found.csv`（オルソログ対ごと、二次調査）
- DB の作り直しは `.venv/bin/python tools/import_sources.py --species sp`、論文の一覧は `tools/fetch_paper_list.py --species sp`

## 記録
- 2026-10-20〜21 一次調査 1 回目（`verified_sp_round1.csv`、717 行）: 作業一覧の区分 1 の上位 400 遺伝子を、エージェント 6 つが
  `docs/curation/drafts/rules_genes_sp.md` の決まりで下書きした（1 遺伝子 5 分の目安、分裂酵母の論文だけ）。下書き 1,004 判定のうち
  「両方の遺伝子に言及」968（本文からの引用 5 を含む）。要旨がタンパク質名で書く行（PCNA・PKA・ヒストン H3 など）は
  `sample_data/sp/protein_names.csv` と `data/sp/complex_groups.csv`（TORC1・TORC2・カルシニューリン・APC/C・CK2）を作って通した。
  残った「片方だけ言及」16 行（M 因子・P 因子・mat2-Pc・TORC1 としか書かない論文など）と、要旨に分裂酵母の語のない 2 行（cnp20）は落とした。
  confirm 469・new 208・correct 24・flag 13・reject 3。見つからず 21 遺伝子。文献で確認した遺伝子 0 → 577（11.3%）。
  下書き（引用の一文つき）と照合の結果は Google Drive の PombePathway調査/2026-10-20_一次調査1回目/。
  気づいたこと: 候補（PomBase の GO・BioGRID）の PMID の要旨に遺伝子名が出ない組が多い（本文か補足表に基づく注釈）。出芽酵母の論文が
  候補に混ざっていた（yap18・bch1・phb1）。記録と向きが逆だった組（atf1 → sty1、mrc1 → rad3・tel1、hri2 → sty1、nse3 → nse2）。
  種間比較で向きが食い違う 14 組は、分解を促すリン酸化を促進と書くか抑制と書くかの書き方の違いが多い（plo1 → rec8、hhp1 → rec8 など）。
- 2026-10-21 一次調査 2 回目（`verified_sp_round2.csv`、296 行）: 作業一覧の上から 400 遺伝子（区分 1 の残り 267 と区分 2 の 133）。
  394 判定のうち「両方の遺伝子に言及」305、本文からの引用 34。要旨がタンパク質名で書くもの（γ-チューブリン・カルモジュリン・eIF2・SUMO・
  アルゴノート・接合型の発現型の名前など）を `sample_data/sp/protein_names.csv` に足した。落とした 44 行は呼び名の違い（P 因子・mde1〜9 の範囲表記・
  Pol II など）と、要旨に分裂酵母の語のない 3 行。confirm 120・new 153・correct 15・flag 4・reject 4。見つからず 129 遺伝子（区分 2 は網羅的な転写因子結合
  だけの遺伝子が多く、原著がない）。文献で確認した遺伝子 577 → 864（16.9%）。reject の例: fcp1 → cdc20（論文の Pol2 は RNA ポリメラーゼ II）、
  cki1 → dss1（キナーゼは CK2）、atf1/pcr1 → ade6（組換えホットスポットの活性化で転写ではない）。
  下書きと照合の結果は Google Drive の PombePathway調査/2026-10-21_一次調査2回目/。
- 2026-10-21 二次調査 1 回目（`verified_sp_pairs1.csv`、93 行、stage は ortholog）: 出芽酵母で文献確認済みの関係をオルソログ対に写した一覧
  （`docs/compare/sp_secondary_worklist.tsv`）から、1:1 のオルソログで転写制御以外、両方に名前のある 400 組。決まりは `docs/curation/drafts/rules_pairs_sp.md`
  （出芽酵母の記録は探す組の手がかりにだけ使う）。分裂酵母の論文で確かめられた組 76、見つからなかった組 327（`docs/curation/sp/pairs_not_found.csv`）。
  120 判定のうち「両方の遺伝子に言及」98、本文からの引用 17。落とした 4 行は要旨が MPF・separase・Cig2 としか書かないもの。
  出芽酵母と形が違った組が 30 ほど: 向きが逆（ndc80 → ark1、atg11 → atg1、cdc2 → cdc18、mrc1・swi1・crb2 → cds1、atg14 → atg38、ire1 → bip1）、
  リン酸化でなく局在や遺伝学（bub1 → bub3、cdc2 → plo1、cdc42 → sec3）、作用が逆（cdc2 → cdc10 は分裂酵母では促進）。
  見つからない組は分裂酵母の個別研究がない領域（ミトコンドリアの組み立て因子、COG・TRAPP・CCT・APC/C の副サブユニット）と、
  出芽酵母の CDK・Aurora・Cdc14 の基質が分裂酵母では個別に報告されていないものに集中する。
  文献で確認した遺伝子 864 → 925（18.0%）。一次だけの関係 988 本、二次で加わった関係 82 本。
  下書きと照合の結果は Google Drive の PombePathway調査/2026-10-21_二次調査1回目/。
- 2026-10-21 二次調査 2 回目（`verified_sp_pairs2.csv`、38 行）: 一覧の次の 268 組（担当 4 つ）。確かめられた組 38、見つからなかった組 230。
  53 判定のうち「両方の遺伝子に言及」38、本文からの引用 10。落とした 1 行は要旨が eIF2α としか書かない gcn2 → tif211。
  照合の道具を、名前の後ろに大文字が続く書き方（Cds1Chk2 など）と fission-yeast の表記も拾うように直した。
  出芽酵母と形が違った組 12 ほど: gcn5 ⊣ set2 は分裂酵母では set2 ⊣ gcn5（同じ H3K36 の修飾の拮抗）、edc3 → dcp2 は活性化でなく結合、
  cwf28 → cdc28・dep1 → clr6・ies6 → ino80 は複合体の構成要素としての結合、pom152 → cut11 は向きが逆の遺伝学、否定の記録 hva22/atg8。
  見つからない組は分裂酵母の論文が 1 件もない遺伝子（EMC・Elongator・GET・GID・コートマー・リボソーム生合成・ミトコンドリア）に集中する。
  下書きと照合の結果は Google Drive の PombePathway調査/2026-10-21_二次調査2回目/。
- 2026-10-22 二次調査 3 回目（`verified_sp_pairs3.csv`、83 行）: 分裂酵母側に公開データの関係（確度 B・C）がある 125 組を先にした 402 組（担当 6 つ）。
  見つからなかった組 307、当たりは約 24%（1・2 回目は 19%・14%）。出芽酵母と形が違った組: ubp3 → nxt3・nro1 ⊣ ofd1・ssa2 ⊣ hsf1（向きが逆）、
  nse6 → smc5（活性化）、mph1 → mad1（局在の階層）、msn5 ⊣ prz1（局在）、pom152 ⊣ cut11（遺伝学）、php2 ⊣ sdh4（鉄の制限）、ksg1 → pck1（結合）など。
  否定の記録: rng3 は非通常型ミオシンに要らない、mph1 は SPB の複製に要らない、mti3 欠失はミトコンドリアの翻訳に影響しない、nbr1 の NVT 経路は Atg1 によらない。
  gtr1/gtr2 → tor2 は論文で向きが食い違う（22344254 と 29199950）ので flag。tti2 → tra1・tra2（31748520）は要旨が yeast としか書かず落とした。
- 2026-10-22 一次調査 3 回目（`verified_sp_round3.csv`、92 行）: 作業一覧の上から 268 遺伝子（区分 1 の残りと区分 2）。関係を書けた遺伝子 71、見つからず 197。
  区分 2 は公開データ（脱ユビキチン化・転写因子の網羅的結合）だけの遺伝子が多く、原著で裏づけられるのは 2〜3 割。
  落とした 19 行は要旨が mde1〜9・eIF2B・Mc・Rpl12 のように書くもの。reject: cki1 → dss1（キナーゼは CK2）。
- 名前の表（`sample_data/sp/protein_names.csv`）と複合体（`data/sp/complex_groups.csv` に condensin・Dsc complex）を足し、
  取り込み（`tools/merge_sp_drafts.py`）が PomBase の別名（rhp51 → rad51 など）も引くようにした。
- 3 回目までで: 文献で確認した遺伝子 1,092（21.3%）。一次調査の関係 1,072 本、二次調査の関係 197 本。
  種間比較: 両種で確認 477・出芽酵母のみ 863・向きが食い違う 18・新規候補 1,319。
- 2026-10-22〜23 4 回目: 二次調査（`verified_sp_pairs4.csv`、63 行。402 組のうち確かめた約 70 組）と一次調査（`verified_sp_round4.csv`、86 行。268 遺伝子のうち関係を書けた 74）。
  出芽酵母と形が違った組: rad3 → brc1・crb2 は γH2A を介した呼び込み、crb2 ⊣ rad3・ctp1 → rad3（向きが逆）、mre11 ⊣ pku70・pku80（向きが逆）、
  spo14 → rer1（向きが逆）、rga1・rga2・rga7・rga8 は Rho1・Rho2 の GAP（相手が違う）など。否定: prf1 は PAF と安定に結合しない。
  オルソログ対応の疑問: プロテアソーム → rsv2（Rpn4 の結合配列がない）、usp107↔SNU71、ppr7 の標的は atp6。
  照合の道具が分裂酵母の複合体の表を読んでいなかった不具合を直した（読み込み時に出芽酵母の表を見ていた）。
- 2026-10-23 事前検索（`tools/prescreen_pairs.py`）: 残り 4,671 組を PubMed で 1 回ずつ検索。1 件以上 572・0 件 4,099（0 件は pairs_not_found に「事前検索で 0 件」）。
  5 回目は 1 件以上の 479 組だけを担当 8 つに渡した。
- 4 回目までで: 文献で確認した遺伝子 1,222（23.8%）。一次調査の関係 1,156 本、二次調査の関係 262 本。種間比較: 両種で確認 538・食い違い 18。
- 2026-10-23 二次調査 5 回目（`verified_sp_pairs5.csv`、219 行）: 事前検索で 1 件以上の 479 組（担当 8）。関係を書けた組は約 230、当たりは約 48%
  （事前検索なしの 1〜4 回目は 14〜24%）。落とした 8 行は HULC（shf1・brl1・brl2）など要旨の書き方によるもの。
  出芽酵母と形が違った組の例: pub1・pub3 → ght5（低グルコースで表面に出すのを助ける）、vcx1 → ppb1（カルシニューリンの活性化に要る）、
  sty1 ⊣ pmk1・tor1 → pmk1（作用が逆）、cdc12 → cdc8・gsk3 → tor2・rad3 → exo1・ctp1 → tel1（向きが逆）、atf1 → cta3（作用が逆）。
  否定: rgt1 は ght1・2・5・8 を制御しない、pct1 と ceg1 は結合しない、psc3 と rad21 は安定な複合体を作らない、ten1 と pot1 は結合しない、
  ras1 によらない cAMP 経路、fab1 は TORC1・TORC2 の活性にほぼ影響しない、shk1 は pmk1 の上流でない。
  名前の取り違え: DB の pdk1 は Ksg1 と別、pbr1 は bgs4 の別名と重なる、bit61 は bit2 の別名と重なる → 照合と事前検索で、
  ほかの遺伝子の正式名と同じ別名を使わないようにした。出芽酵母の TOR1・TOR2 を分裂酵母の tor1・tor2 に写した組は、TORC1 と TORC2 の触媒の名前が逆なのでずれる。
- 5 回目までで: 文献で確認した遺伝子 1,325（25.8%）。一次調査の関係 1,156 本、二次調査の関係 491 本。
  種間比較: 両種で確認 772・出芽酵母のみ 6,285（うち事前検索で 0 件のもの多数）・向きが食い違う 45・新規候補 1,876。二次調査は残り 22 組でほぼ一巡した。
- 2026-10-23 二次調査 6 回目（`verified_sp_pairs6.csv`、11 行）: 残り 20 組。二次調査はこれで一巡。
- 2026-10-23 出芽酵母側の確認（出芽酵母版の `sample_data/literature/verified_sc_from_sp1.csv`、343 行）: 分裂酵母にだけ文献のある関係の出芽酵母の組のうち、
  出芽酵母の事前検索（`tools/prescreen_sc.py`）で 1 件以上の 528 組を担当 8 つで確かめた。出芽酵母の論文で関係を書けた組は約 390、見つからない組 199。
  書けた組の多くは出芽酵母でもよく知られた関係（TUP1 ⊣ FBP1、YAP1 → CTT1、BUB1 → SGO1 など）で、出芽酵母版の DB に文献付きで入っていなかった
  （出芽酵母版の一次調査は遺伝子ごとに 1〜2 本で止めたため）。種間比較で出芽酵母版の抜けが見つかった例として記録する。
  否定の記録: MBP1 は Clb2-Cdc28 と結合しない、Tel1 による Rad53 のリン酸化は Ddc1 によらない、Sgo1 は CPC の局在に要らない、
  Cab3 は Ppz1 を阻害しない、Bub1 と Mad3 の TPR は安定な複合体を作らない、Kin28 は Cdc28 を制御しない、など。
  照合の道具が MeSH の生物種の見出しも見るようにした（要旨に種名の語がない論文を酵母の論文と判定できなかったため）。
  TOR・PKA を総称でしか書かない 6 行は落とした。
- 6 回目までで: 種間比較は両種で確認 1,081・出芽酵母のみ 6,400・分裂酵母のみ 1,444・向きが食い違う 55・未調査 224。
  新規候補（分裂酵母のみ）のうち出芽酵母側に個別実験の公開データ（YEASTRACT+・BioGRID）の記録があるもの 69。
  例: Sko1（出芽酵母）は Atf1（分裂酵母）のオルソログだが、ストレス遺伝子に対する記録の向きが逆（YEASTRACT+ は抑制、分裂酵母の文献は促進）。
