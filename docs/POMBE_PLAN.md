# 分裂酵母版の計画（種間比較）

2026-10-20 に設計を決めた。対象は分裂酵母 *Schizosaccharomyces pombe*。出芽酵母版と同じ形の情報収集とツールを作り、
三つの目的に答える。進み具合は `docs/TODO.md` の「分裂酵母版」に書く。

## 1. 目的と決めたこと

| 項目 | 決定 |
|---|---|
| 主目的 | 種間比較による新規発見。自動作成の到達度と情報源の差は、同じ作業の副産物として記録する |
| 新規候補の確かめ方 | 研究室で出芽酵母を使って実験する。そのため「分裂酵母で文献確認済み、出芽酵母で未報告」の関係を優先して並べる |
| 転写制御の層 | 分裂酵母には YEASTRACT+ に相当する一括データがない。PomBase の GO 注釈の has_input と、遺伝子ごとの文献確認で埋める |
| DB とコード | 同じリポジトリ。コードは共通にして種の設定を外に出し、DB は種ごとに分ける。比較用の DB を別に作る。ブラウザ版の公開先は種ごとに分ける |
| 文献確認の範囲 | 出芽酵母側に文献確認済みの関係があるオルソログを持つ遺伝子は全部。残りは層化抽出で到達度だけ測る |
| 文献確認の段階 | 二段階。一次は分裂酵母だけで探す。二次は出芽酵母で確認済みの関係のオルソログ対を探す。根拠欄の印で区別する |
| 期限 | 特にない。出芽酵母版と同じ密度で進める |

## 2. 種の記号と置き場所

種の記号は `sc`（出芽酵母）と `sp`（分裂酵母）。既存の出芽酵母版のファイルは動かさず、分裂酵母版を並べて置く。

| 置き場所 | 出芽酵母版 | 分裂酵母版 |
|---|---|---|
| 元データ | `raw_data/` | `raw_data/sp/` |
| 精査済み・文献の CSV | `sample_data/`、`sample_data/literature/` | `sample_data/sp/`、`sample_data/sp/literature/` |
| 同梱 DB | `data/pathways.db`、`data/expression.db` | `data/sp/pathways.db`、`data/sp/expression.db` |
| 補助表 | `data/protein_names.csv`、`data/complex_groups.csv`、`data/complex_portal.tsv` | `data/sp/` に同名で置く |
| 文献調査の記録 | `docs/curation/` | `docs/curation/sp/` |
| 比較 | なし | `data/compare/orthologs.tsv`、`data/compare/relations.tsv`、`docs/compare/` |
| ブラウザ版 | Raico-lab/pathways_viewer_sc | Raico-lab/pathways_viewer_sp |
| 調べ物の中間ファイル | Google Drive の TorPathway調査/ | Google Drive の PombePathway調査/ |

種の設定は `pathways_app/species.py` に一つの表としてまとめ、以下を持たせる。

- 種の記号、学名、表示名、NCBI の分類番号（sc は 559292、sp は 284812）
- 系統名の形式（sc は `Y[A-P][LR]\d{3}[WC]`、sp は `SP[ABC]C?\d+\.\d+c?` など。PomBase の実物で確かめる）
- 遺伝子名の表記（sc は大文字、sp は小文字。タンパク質は頭文字だけ大文字で語尾の p は付かない）
- 元データの取り込み部品の一覧と、各ファイルの置き場所
- PubMed の検索に付ける種名の絞り込み語

`tools/import_sources.py`、`tools/build_expression.py`、`tools/verify_literature.py`、`tools/make_gene_worklist.py`、
`tools/fetch_paper_list.py`、`tools/build_web.py`、`tools/publish_web.py` は `--species sp` で切り替える。
既定は `sc` にして、出芽酵母版の動きを変えない。

## 3. 情報源の対応表

| 出芽酵母版の層 | 分裂酵母側 | 取得先・ライセンス | 状況 |
|---|---|---|---|
| SGD_features.tab | PomBase の `gene_IDs_names_products.tsv`。系統名・遺伝子名・産物の説明・UniProt の番号・別名 | https://www.pombase.org/ の monthly_releases の gene_names_and_identifiers。CC BY 4.0。引用は PomBase 2026 の論文（PMID 41518600） | 2026-10-20 取得・取り込み済み（タンパク質をつくる遺伝子 5,126） |
| protein_names.csv | 同じファイルの別名の列から作る | 同上 | 作成済み（2,105 件） |
| オルソログ対応 | PomBase の `pombe_cerevisiae_orthologs.txt`。手作業で確かめた対応で、1 対多は縦棒で区切る | monthly_releases の curated_orthologs。CC BY 4.0 | 2026-10-20 取得。`data/compare/orthologs.tsv`（対 5,294。1:1 2,750） |
| YEASTRACT+ | 相当なし。PomBase の GO 注釈のうち転写制御の語に has_input が付いたものと、文献確認で埋める | PomBase の GO 注釈ファイル。CC BY 4.0 | 取り込み済み。DNA 結合（網羅的）2,682・活性化 438・抑制 42。層ごと欠ける最大の差 |
| BioGRID TAB3 の Biochemical Activity | 同じく分裂酵母の TAB3。`BIOGRID-ORGANISM-Schizosaccharomyces_pombe_972h-<版>.tab3.txt` | https://downloads.thebiogrid.org/ 。MIT | 2026-10-20 取得。酵素活性 620 行、484 本（出芽酵母は 6,031 組） |
| BioGRID-PTM | 同じファイルの分裂酵母の行 | 同上 | 4 行だけ（ユビキチン化）。取り込まない |
| UniProt | 分裂酵母の確認済みタンパク質。分類番号 284812 | https://rest.uniprot.org/ 。CC BY 4.0 | 2026-10-20 取得。修飾を担う酵素 12 組・活性の調節 1 件 |
| Complex Portal | 分裂酵母の複合体。`284812.tsv` | https://ftp.ebi.ac.uk/pub/databases/intact/complex/ 。CC0 | 2026-10-20 取得。145 件。PomBase の複合体の注釈 430 件もカテゴリにした |
| GO-CAM | PomBase の月次版 go-cam_pathways/gocam_py_models/（YAML） | PomBase。CC BY 4.0 | 未取得。GO 注釈の has_input で先に埋めたので後回し |
| Alliance | PomBase は Alliance の加盟機関ではないため使わない | | 使わない |
| Deleteome | 相当なし。Bioneer の破壊株は表現型のみ | | 向きの推定に使えない層 |
| SPELL の条件別発現 | PomBase の定性の発現記録（文献由来の増加・減少、PMID つき）。測定値の時系列は Bähler 研の置き場に接続できず未取得 | PomBase。CC BY 4.0 | 2026-10-20 取り込み済み。`tools/build_expression_sp.py` → `data/sp/expression.db`（論文 × 条件 651、遺伝子 × 条件 8,184）|
| 細胞周期の発現 | Rustici 2004、Oliva 2005、Peng 2005 の同調培養 | GEO | 未着手。`tools/cell_cycle_peaks.py` を種の設定で動かす |
| Leutert 2023 のリン酸化 | 細胞周期のキナーゼの基質は Swaffer 2018 *Cell Rep*（PMID 29996109）。条件別の大規模データは探す | 各論文 | 未着手 |
| paralogs.tsv、YGOB | 使わない。全ゲノム重複がないため | | 不要 |
| KEGG | 使わない。出芽酵母版と同じ理由 | | 不要 |

取得したら `raw_data/sp/README.md` に版と取得日を書き、`DATA_LICENSES.md` と `data/sources.json` に加える。
3 か月ごとの取り直しは `tools/remind_updates.py` に分裂酵母の分も足す。

## 4. 名前の照合

分裂酵母では遺伝子名での照合が出芽酵母より危ない。次の規則にする。

- 照合と比較は系統名とオルソログ対応で行う。遺伝子名は表示にだけ使う
- 同名の別遺伝子がある。分裂酵母の cdc2 は CDK、出芽酵母の CDC2 は DNA ポリメラーゼ δ。TOR の名前も逆で、分裂酵母の TORC1 の触媒は Tor2、TORC2 は Tor1
- PubMed の検索は常に種名で絞る。要旨の照合は大文字小文字を区別せず、語尾の p を付けない
- 別名は PomBase の synonyms の列を最初から `data/sp/protein_names.csv` に入れる
- 複合体は `data/sp/complex_groups.csv` を Complex Portal から作り、`data/compare/` で出芽酵母の複合体と対応づける。構成の違う複合体は対応づけず、両種の表に書く

## 5. 文献確認の二段階

出芽酵母版の規則（`docs/curation/drafts/rules_genes.md`）をそのまま使い、根拠欄の印だけ変える。

| 段階 | 探し方 | 根拠欄の印 | 見つからずの記録 |
|---|---|---|---|
| 一次 | 分裂酵母の種名と遺伝子名だけで PubMed を探す。出芽酵母の知識は使わない | 文献で確認 | `docs/curation/sp/genes_not_found.csv` の一次の列 |
| 二次 | 出芽酵母で文献確認済みの関係のオルソログ対を探す。関係の組を指定して探す | 文献で確認（オルソログから） | 同じファイルの二次の列。組ごとに記録 |

一次と二次を分ける理由は、二次の増え方そのものが「オルソログからの推論でどれだけ補えるか」の数字になり、
一次だけの記録が「分裂酵母のみ」の関係の候補になるため。
二次で確かめた関係は、一次で確かめたものと同じ重さで DB に入れる。

順番は、出芽酵母側に文献確認済みの関係があるオルソログを持つ遺伝子を中心の経路に近い順に 400 ずつ。
残りの遺伝子は、働きの分からない遺伝子を `tools/triage_unknown_genes.py` でふるい分けた後、層化抽出で 400 を一回だけ見る。
抽出の層は、PubMed の件数の桁で分ける。

## 6. 比較と新規候補の定義

`data/compare/relations.tsv` に、オルソログ対で結んだ関係を一行ずつ置く。列は、sc の組、sp の組、オルソログの型（1 対 1、1 対多、多対多）、
種類、sc の根拠の階級、sp の根拠の階級、sc の向き、sp の向き、分類。

分類は四つ。

| 分類 | 条件 |
|---|---|
| 両種で確認 | 両方に文献確認済みの関係がある |
| 出芽酵母のみ | sc に文献確認済み、sp は一次と二次の両方で見つからず |
| 分裂酵母のみ | sp に文献確認済み、sc は文献確認で見つからず |
| 向きが食い違う | 両方にあり、促進と抑制が逆 |

「見つからず」の記録が両種に要る。記録がない組は「未調査」として四分類に入れない。

新規候補は「分裂酵母のみ」のうち、出芽酵母側の一括データに向きなしの記録があるものを上に置く。
後押しの強さは、BioGRID の酵素活性の記録、Deleteome の破壊株の発現、Leutert 2023 のリン酸化、の順に見る。
候補の一覧は `docs/compare/candidates.tsv` に出し、実験で確かめる組を研究室で選ぶ。
「出芽酵母のみ」も同じ形で出すが、実験の対象にはしない。

## 7. 記録する数字

出芽酵母版と同じ数字を分裂酵母版でも出し、`docs/compare/summary.md` に並べる。

- 自動作成の到達度: 遺伝子の総数、一括取り込みだけで関係を持つ遺伝子の割合、一次の文献確認で関係を持つ割合、二次を加えた割合、見つからずの割合。遺伝子あたりの PubMed の件数で層を分けて同じ数字を出す
- 情報源の差: 層ごとの件数と、層の有無。向きの付いた関係の割合
- 種間比較: 四分類の件数、オルソログの型ごとの内訳、新規候補の数

## 8. 工程

1. 種の設定を作り、出芽酵母版が `--species sc` の既定で今までどおり動くことを確かめる（2026-10-20 済み。`pathways_app/species.py`、`main.py --species sp`）
2. PomBase の遺伝子一覧・別名・オルソログ対応を取り、`data/sp/pathways.db` に遺伝子を登録する（2026-10-20 済み）
3. BioGRID・BioGRID-PTM・UniProt・Complex Portal・GO 注釈を取り込む。出典の食い違いは `docs/sp_source_conflicts.tsv` に出す（2026-10-20 済み。`tools/import_sp.py`。関係 6,152 本、関係を持つ遺伝子 2,460）
4. 比較用の `data/compare/orthologs.tsv` を作り、出芽酵母版の文献確認済みの関係をオルソログ対に写して「未調査」の一覧を出す（2026-10-20 済み。`tools/compare_species.py` → `docs/compare/sp_secondary_worklist.tsv` 7,124 組）
5. 一次の文献確認を 400 遺伝子ずつ回す。回を終えるたび `tools/fetch_paper_list.py --species sp`（1 回目 2026-10-21 済み: 717 行、文献で確認した遺伝子 577。手順は下書き → `tools/verify_literature.py --species sp` → `tools/merge_sp_drafts.py --verify`）
6. 二次の文献確認を関係の組ごとに回す（1 回目 2026-10-21 済み: 400 組のうち 76 組で確かめ、327 組は見つからず。`docs/curation/drafts/rules_pairs_sp.md`）
7. 条件別の発現と細胞周期の発現を集め、`data/sp/expression.db` を作る（2026-10-20 に PomBase の定性の記録で作った。細胞周期の時期の発現の山は未着手）
8. 四分類と新規候補を出し、`docs/compare/summary.md` にまとめる
9. ブラウザ版を Raico-lab/pathways_viewer_sp に公開する（2026-10-21 済み: https://raico-lab.github.io/pathways_viewer_sp/ ）。出芽酵母版の使い方のスライドと操作ガイドに分裂酵母版の節を足す（未）

## 9. 落とし穴

- 分裂酵母の遺伝子名は出芽酵母の名前と衝突する。名前で突き合わせない
- 複合体の構成が種で違うので、枠からの線は複合体単位で比べない。遺伝子対で比べる
- 二次の調査で見つけた関係を一次の数字に混ぜない。印で分け、集計で分ける
- 分裂酵母の文献は出芽酵母より少ない。到達度の比較は PubMed の件数で層を分けた上で行う
- PomBase の月次版は版ごとに列が変わる。取得した版の README を `raw_data/sp/` に置く
