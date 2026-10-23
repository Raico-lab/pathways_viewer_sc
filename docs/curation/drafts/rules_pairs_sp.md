# 下書きの決まり（分裂酵母の二次調査: オルソログ対、2026-10-21）

目的: 出芽酵母で文献確認済みの関係を、PomBase のオルソログ対応で分裂酵母の遺伝子の組に写した一覧
（`docs/curation/drafts/sp/pairs1/pairs_worklist_partK.tsv`）について、**組ごとに**、分裂酵母の論文でその関係が書かれているかを調べる。
書かれていれば関係の行を作り、書かれていなければ「見つからない」に記録する（どちらでもその組は済みになる）。
一次調査（`rules_genes_sp.md`）と同じ決まりで書き、違いは次のとおり。

## 二次調査の決まり（いちばん大事）
- 出芽酵母の記録（列 sc_source・sc_target・sc_type・sc_effect・sc_evidence）は**どの組を探すかの手がかりにだけ使う**。
  行に書く内容（種類・作用・条件・性質）は分裂酵母の論文に書かれていることだけ。出芽酵母の記録を写さない
- 分裂酵母の論文に、その組の関係が**出芽酵母と違う形**（向きが逆・種類が違う・作用が逆）で書かれていれば、分裂酵母の論文のとおりに書く
  （status は `new`。note に「出芽酵母の記録は …」と書く）。関係が否定されていれば（「分裂酵母では X は Y をリン酸化しない」など）、
  `pairs_not_found` に理由を書く（否定の記録として note に「否定: …」）
- 探し方: `pm.py search "<sp_source>[tiab] AND <sp_target>[tiab]"` を基本に、別名（`data/sp/protein_names.csv`、PomBase の別名）でも探す。
  2〜3 回の検索で見つからなければ見つからないとする。目安は 1 組 3 分
- 一次調査で同じ組がすでに `sample_data/sp/literature/verified_sp_round1.csv`・`verified_sp_round2.csv` にあれば（列 sp_level が A の組は一覧に入っていない）、書かない
- 列 `stage` は `ortholog`。`verified_on` は `2026-10-21`

## 事前検索の結果を先に見る（2026-10-23 から）
- `docs/curation/sp/pairs_prescreen.tsv` に、組ごとの PubMed の件数（列 count）と上位 20 本の PMID（列 pmids）、使った検索式（列 query）がある
  （`tools/prescreen_pairs.py`。両方の遺伝子の名前・別名と分裂酵母の絞り込みで 1 回ずつ検索したもの）
- 件数 0 の組は担当の一覧に入れていない。一覧の組は件数が 1 以上なので、まず列 pmids の要旨をまとめて読む（`pm.py abs PMID ...`）。
  そこで決まらないときだけ、別の名前で検索し直す
- 検証（2026-10-23）: 担当が確かめた 209 組のうち 89% は事前検索で 1 件以上、見つからなかった組の 92% は 0 件。
  落ちるのは本文にだけ書かれた関係と、要旨がヒストン H3 などの総称で書く組

## 触ってよいファイル
- 書く: スクラッチパッドの担当フォルダ `p1_partK/` の中の `pairs_partK.csv`（関係の下書き。列は一次調査と同じ 22 列）・
  `pairs_not_found_partK.csv`（列: `sp_source,sp_target,sc_source,sc_target,searched_on,read_pmids,note`）・照合の結果 `pairs_partK.verify.tsv`・作業用の一時ファイル
- それ以外（`sample_data/`・`data/`・DB・`docs/`・コード）は**触らない**

## 仕上げ
1. `.venv/bin/python tools/verify_literature.py pairs_partK.csv --out pairs_partK.verify.tsv --species sp` で照合し、PMID が合わない・引用が見つからない・
   遺伝子が要旨に出てこない行を直すか消す（遺伝子が本文にだけ出てくる場合は、本文から引用していればよい）。「酵母の論文」が no の行は使わない
2. 担当の組が全部、下書きの行か pairs_not_found のどちらかに入っていることを確かめる
3. 最後に、関係を書けた組の数・見つからない組の数・status ごとの行数・出芽酵母と違う形だった組・気づいたことを日本語で短く報告する
