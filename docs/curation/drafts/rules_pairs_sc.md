# 下書きの決まり（出芽酵母側の確認: 分裂酵母にだけ文献のある関係、2026-10-23）

目的: 分裂酵母で文献確認済みの関係を、PomBase のオルソログ対応で出芽酵母の遺伝子の組に写した一覧
（`docs/curation/drafts/sc_pairs/sc_worklist_partK.tsv`）について、**組ごとに**、出芽酵母の論文にその組の関係が書かれているかを調べる。
これで「分裂酵母では確かめられ、出芽酵母では未報告」の新規候補を確定させる（研究室で出芽酵母を使って実験で確かめる候補）。

## 決まり
- 一覧の組は、事前検索（`tools/prescreen_sc.py`）で両方の遺伝子名を含む出芽酵母の論文が 1 本以上あった組。列 pmids の要旨を先に読む
- **出芽酵母（Saccharomyces cerevisiae）の論文だけ**を使う。分裂酵母の記録（列 sp_pairs・sp_type・sp_effect）は探す組の手がかりにだけ使い、
  行に書く内容は出芽酵母の論文に書かれていることだけ
- 出芽酵母の論文に、その組の関係（向き・種類は問わない）が書かれていれば関係の行を書く。分裂酵母と同じ形なら status `new`、note に
  「分裂酵母と同じ形」、違えば status `new`、note に「分裂酵母の記録は …」
- 書かれていなければ `sc_not_found_partK.csv` に、読んだ PMID と理由を書く（同じ論文に両方出てくるだけ、など）。否定（関係がないと書かれている）なら note に「否定: …」
- 遺伝子名は SGD の標準名（大文字。DB の gene_name）。`sqlite3 data/pathways.db "select gene_name from proteins where gene_name='名前'"` で確かめる
- 1 つの PMID からは引用を 1 つだけ書く（照合が 1 対 1 のため）

## 触ってよいファイル
- 書く: スクラッチパッドの担当フォルダの中の `sc_partK.csv`（下書き。出芽酵母版の確認済み CSV `sample_data/literature/verified_round47.csv` と同じ 21 列）・
  `sc_not_found_partK.csv`（列: `sc_source,sc_target,sp_source,sp_target,searched_on,read_pmids,note`）・照合の結果・作業用の一時ファイル
- それ以外（`sample_data/`・`data/`・DB・`docs/`・コード）は**触らない**

## 書き方
- 列と書き方は出芽酵母版の決まり `docs/curation/drafts/rules_genes.md` と同じ（`evidence` に要旨か本文の一文をそのまま写す、`verified_on` は作業日）
- PubMed: `.venv/bin/python <スクラッチパッド>/pm.py searchraw "検索式 AND (cerevisiae OR \"budding yeast\")" 20`（searchraw は分裂酵母の絞り込みを付けない）、
  `... pm.py abs PMID ...`

## 仕上げ
1. `.venv/bin/python tools/verify_literature.py 下書き.csv --out 結果.tsv`（--species は付けない。出芽酵母の名前で照合する）で照合し、合わない行を直すか消す
2. 担当の組が全部、下書きの行か sc_not_found のどちらかに入っていることを確かめる
3. 関係を書けた組の数・見つからない組の数・分裂酵母と同じ形だった組と違う形だった組・気づいたことを日本語で短く報告する
