# 下書きの決まり（出芽酵母版の掘り下げ: 公開データの記録の文献確認、2026-10-25）

目的: 出芽酵母版の DB で、公開データ（BioGRID の個別実験・SGD の GO 注釈・UniProt など）に記録はあるが、文献で確認していない組
（`docs/curation/drafts/sc_public/worklist_partK.tsv`）について、**組ごとに**、出芽酵母の論文にその関係が書かれているかを確かめる。
書かれていれば関係の行を作り、書かれていなければ「見つからない」に記録する。

## 決まり
- 一覧の組は、事前検索（`tools/prescreen_sc_public.py`）で両方の遺伝子名を含む出芽酵母の論文が 1 本以上あった組。列 pmids の要旨を先に読む。
  列 evidence は公開データの記録（出典・PMID）。その PMID の要旨も読む
- **出芽酵母（Saccharomyces cerevisiae）の論文だけ**を使う。論文に書かれていないことは書かない。推測で埋めない
- 公開データの記録と論文が合えば status `confirm`、作用・種類が違えば `correct`（論文のとおりに書く）、関係が誤りなら `reject`
  （note に理由）、記録は残すが注記が要るなら `flag`。一覧にない別の関係が同じ論文にはっきり書かれていれば `new` で足してよい
- 列と書き方は出芽酵母版の `docs/curation/drafts/rules_genes.md` と同じ（21 列。`evidence` に要旨か本文の一文をそのまま写す、
  `verified_on` は作業日）。性質の列（`docs/curation/literature_fields.md`）は論文に書かれているときだけ
- 1 つの PMID からは引用を 1 つだけ書く（照合が 1 対 1 のため）
- Tor1 と Tor2 を区別しない「TOR」「TORC1」だけの論文は、TOR1・TOR2 の行には使わない（複合体名 TORC1 を CSV に書くのはよい）
- 遺伝子名は SGD の標準名（DB の gene_name）。`sqlite3 data/pathways.db "select gene_name from proteins where gene_name='名前'"` で確かめる

## 触ってよいファイル
- 書く: スクラッチパッドの担当フォルダの中の `pub_partK.csv`（下書き）・`pub_not_found_partK.csv`（列: `source,target,searched_on,read_pmids,note`）・
  照合の結果・作業用の一時ファイル
- それ以外（`sample_data/`・`data/`・DB・`docs/`・コード）は**触らない**

## 仕上げ
1. `.venv/bin/python tools/verify_literature.py 下書き.csv --out 結果.tsv`（--species は付けない）で照合し、合わない行を直すか消す。
   「酵母の論文」が no の行は使わない（MeSH も見るので、出芽酵母の論文なら yes になる）
2. 担当の組が全部、下書きの行か pub_not_found のどちらかに入っていることを確かめる
3. 関係を書けた組の数・見つからない組の数・status ごとの行数・公開データの記録と違った組・照合の判定の内訳を日本語で短く報告する

## YEASTRACT+ だけが根拠の組（2 回目以降、`docs/curation/drafts/sc_public<N>/`）
- 網羅的な ChIP や発現解析の一覧だけで、その組を個別に述べていない論文は根拠にしない（見つからないに記録する）。
  転写因子が標的のプロモーターに結合する・発現を制御すると、要旨か本文に組として書かれているときに行を作る
- 事前検索には別名の衝突による他の生物や別遺伝子の論文が混じる（CST6 の別名 ACA2、DLD2 の別名 AIP2、FHL1 とヒトの FHL-1 など）
- 論文が逆向きの関係だけを書くときは、一覧の組を見つからないに入れ、逆向きの組を `new` で足す

## 複合体名だけの論文の再確認（`docs/curation/drafts/sc_complex/`、2026-10-26）
- 要旨が複合体や組の名前だけを書く論文は、source か target に `data/complex_groups.csv` の label を書く
  （例: `MBF`・`SBF`・`HAP complex`・`Msn2/4`・`Ino2-Ino4`・`Cyc8-Tup1`・`Rtg1-Rtg3`・`Oaf1-Pip2`・`Fkh1/2`・`TORC1`）。
  取り込みで構成遺伝子ごとの関係に広がり、照合は複合体の別名を言及とみなす
- 論文が構成遺伝子の 1 つを名指しするときは、その遺伝子の行にする（複合体名にはしない）
- TORC1・TORC2 と書く論文は複合体名で書き、TOR1・TOR2 の行にはしない
- 一覧の組の向きと逆、または別の構成遺伝子の関係だけが書かれていれば、従来どおり見つからないに入れて `new` で足す
