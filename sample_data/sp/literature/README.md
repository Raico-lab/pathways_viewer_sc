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
