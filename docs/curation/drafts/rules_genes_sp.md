# 下書きの決まり（分裂酵母の遺伝子の裏どり、一次調査、2026-10-20）

出芽酵母版の `rules_genes.md` と同じ目的・同じ形式。**分裂酵母 *Schizosaccharomyces pombe* の論文だけ**を使う。
目的: 担当の一覧（`docs/curation/drafts/sp/genes_worklist_partK.tsv`）の**遺伝子ごとに**、論文で確かめた関係を **1 本以上**作る。
見つからなければ「見つからない」に記録する（どちらでもその遺伝子は済みになる）。全部の関係を確かめる必要はない。
**論文に書かれていないことは書かない。推測で埋めない**。PMID・題名・引用は必ず自分で PubMed から取る（記憶から書かない）。

## 一次調査の決まり（いちばん大事）
- これは「分裂酵母だけで何が分かるか」を測る調査。**出芽酵母（Saccharomyces cerevisiae）やヒトの知識から関係を推し量らない**。
  出芽酵母のオルソログ（TOR1 や HOG1 など）の名前で検索しない。分裂酵母の論文に書かれている関係だけを書く
- 分裂酵母の遺伝子名は出芽酵母と**同じ名前で別の遺伝子**のことがある（分裂酵母の cdc2 は CDK、出芽酵母の CDC2 は DNA ポリメラーゼ δ。
  分裂酵母の TORC1 の触媒は tor2、TORC2 は tor1）。検索結果が出芽酵母の論文なら使わない
- 要旨は Cdc2・Sty1 のようにタンパク質名（頭文字が大文字）で書かれる。DB の遺伝子名は小文字（cdc2・sty1）。CSV には小文字の遺伝子名を書く
- 名前のない遺伝子は系統名（SPAC1002.07c など）で書く。別名は `data/sp/protein_names.csv`（name → gene）で引ける

## 触ってよいファイル
- 書く: スクラッチパッドの担当フォルダ `genes_partK/` の中の `genes_partK.csv`（下書き）・`genes_not_found_partK.csv`（見つからない遺伝子）・
  照合の結果 `genes_partK.verify.tsv`・作業用の一時ファイル
- それ以外（`sample_data/`・`data/`・DB・`docs/`・コード）は**触らない**。DB の作り直しもしない。`pm.py` は書き換えない

## 論文の探し方
- PubMed: `.venv/bin/python <スクラッチパッド>/pm.py search "検索式" 20`（題名の一覧。分裂酵母の絞り込みが自動で付く）、
  `... pm.py abs PMID [PMID ...]`（題名と要旨）。検索式の例: `sty1[tiab] AND phosphorylat*`、`"Pmk1"[tiab]`、`SPAC1002.07c[All Fields]`
- 本文（PMC にあるもの）: `curl -s "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC番号/fullTextXML"`
- DB にある遺伝子か: `sqlite3 data/sp/pathways.db "select gene_name, description from proteins where gene_name='名前' or standard_name='名前'"`

## 1 遺伝子の進め方（早いものから試す）
1. 列「候補」に PMID つきの関係があれば、その要旨を読む。要旨（か本文）に関係が書かれていれば、その関係を書く（status `confirm`、
   作用が記録と違えば `correct`、記録が誤りなら `reject`。reject も 1 本の確認に数える）。候補の多くは PomBase の GO 注釈
   （キナーゼ → 基質、転写因子 → 標的、GAP・GEF など）か BioGRID の酵素活性で、組と PMID が付いている
2. なければ、その遺伝子の働きを調べた原著を PubMed で探す（例: `"gad8"[tiab]`、別名も）。
   要旨に、**ほかの分裂酵母の遺伝子との関係**（リン酸化する・結合して働く・転写を制御する・分解する・局在を決める など）が書かれていれば、
   その関係を書く（一覧にあれば `confirm`、なければ `new`）。説明の欄（PomBase の産物の説明）に出てくる相手から探すと早い
3. 転写因子の DNA 結合（網羅的な実験）だけの遺伝子は、その遺伝子の発現を制御する転写因子を名指しした論文を探す
4. 見つからなければ `genes_not_found_partK.csv` に、読んだ PMID と理由を書く。目安は 1 遺伝子 5 分ほど。
   論文がほとんどない遺伝子は、1 回検索して無ければすぐ not_found でよい

1 遺伝子につき 1〜2 本で十分。読んだ論文にほかの関係（担当の遺伝子どうしでも、外の遺伝子でも）がはっきり書かれていれば、それも書いてよい。

## 下書きの列（出芽酵母版の `sample_data/literature/verified_round47.csv` と同じ並びに `stage` を足す）
`source_protein,target_protein,interaction_type,effect,direct,condition,pmids,evidence,confidence,status,note,verified_on,verified_note,partner,site,evidence_kind,necessity,redundant_with,strength,layer,timing,stage`

- `source_protein`・`target_protein`: 分裂酵母の遺伝子名（小文字。DB の gene_name。無い遺伝子は系統名）。向きは作用する側 → 受ける側
- `interaction_type`: `phosphorylation`・`dephosphorylation`・`ubiquitination`・`deubiquitination`・`acetylation`・`methylation`・`sumoylation`・`proteolysis`・
  `transcription`・`activation`・`inhibition`・`binding`・`localization`・`enzymatic`・`other` から
- `effect`: 下流の**機能**への作用 `activate`・`inhibit`。論文から向きが言えないとき（複合体の構成要素どうしの結合など）は `none`。
  条件で向きが逆になるときは `none` にして `note` に条件ごとの向きを書く
- `direct`: `direct` か `via 遺伝子名` か `直接かは不明`
- `condition`: 論文が条件を書いているときだけ。決まった日本語で（`docs/curation/request_core_pathways.md` の「条件の書き方」。
  `窒素飢餓`・`浸透圧ストレス`・`酸化ストレス`・`熱ショック`・`DNA 損傷`・`G1 期`・`分裂期` など）。働く場面は `note` へ
- `pmids`: 実際に読んだ論文だけ（`;` 区切り、最大 3）
- `evidence`: その論文の**要旨か本文から一文をそのまま写す**（英語。言い換えない。照合で文字列の一致を調べる。リポジトリには入れず、
  照合が済んだら私が空にして Google Drive に退避する）
- `confidence`: `high`（直接の実験）・`medium`（間接・複数の弱い証拠）・`low`
- `status`: `confirm`・`correct`・`new`・`reject`・`flag`（記録は残すが注記。理由を note に）
- `verified_on`: `2026-10-20`。`verified_note`: 日本語で「要旨: …（PMID）」の形で読み取れたこと
- `stage`: `primary`（この調査は全部これ）
- 性質の列（`docs/curation/literature_fields.md`）: 論文に書かれているときだけ。転写制御の `layer` は `expression`

## 見つからない遺伝子
`genes_not_found_partK.csv`: `gene,searched_on,read_pmids,note`（`searched_on` は `2026-10-20`。note に検索式と、見つからなかった理由を日本語で短く）

## 仕上げ
1. `.venv/bin/python tools/verify_literature.py genes_partK.csv --out genes_partK.verify.tsv --species sp` で照合し、PMID が合わない・引用が見つからない・
   遺伝子が要旨に出てこない行を直すか消す（遺伝子が本文にだけ出てくる場合は、本文から引用していればよい）。「酵母の論文」が no の行は使わない
2. 担当の遺伝子が全部、下書きの行か not_found のどちらかに入っていることを確かめる
3. 最後に、関係を書けた遺伝子の数・not_found の数・status ごとの行数・気づいたことを日本語で短く報告する
