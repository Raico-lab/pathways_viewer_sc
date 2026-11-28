#!/usr/bin/env python3
"""Pathways Viewer の地図の DB を、AI から引ける MCP サーバー（標準入出力）。Python 3.9 以上の標準ライブラリだけで動く。

DB の取り先（種ごと。sc = 出芽酵母、sp = 分裂酵母）:
- 環境変数 PATHWAYS_DB_SC・PATHWAYS_DB_SP に SQLite のパスがあれば、それを読む（手元の最新の DB を使うとき）
- なければ公開中のブラウザ版から取る（https://raico-lab.github.io/pathways_viewer_<種>/manifest.json の data/pathways.db.gz）。
  取ったものは ~/.cache/pathways-mcp/<種>/ に置き、起動後に最初に使うとき manifest の sha256 と比べて新しければ取り直す。
  つながらなければ置いてあるものを使う

道具:
- info: DB の版・件数・各欄の意味・作用の向きの扱い
- find_genes: 遺伝子名・系統名・説明の語で遺伝子を探す
- gene: 1 遺伝子の説明・属する複合体・直接の上流と下流の数
- relations: 1 遺伝子の直接の下流（または上流）の関係をすべて。種類・作用・確度・PMID・条件・部位・根拠欄
- downstream: 何段か先までの下流（または上流）。遺伝子ごとに最短の段数と、最短の経路の本数を作用の向き別に数えたもの
- paths: 2 遺伝子の間の、矢印の向きにたどれる経路（段ごとの関係と、掛け合わせた作用）

作用の向き: activate = 促進、inhibit = 抑制、none = 不明。不明の関係は「促進にも抑制にもなりうる」として、
決まった関係と同じ重さでたどる。経路の作用は段ごとの作用を掛け合わせ、途中に不明の段があれば unknown とする。
同じ組に促進と抑制の両方の記録があれば、その段は unknown とする。

Claude Code への登録の例:
  claude mcp add pathways -- python3 /path/to/pathways_mcp.py
  claude mcp add pathways -e PATHWAYS_DB_SC=/path/to/data/pathways.db -- python3 /path/to/pathways_mcp.py
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sqlite3
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

SERVER_NAME = "pathways"
SERVER_VERSION = "1.0.0"
SPECIES = {
    "sc": {"title": "Saccharomyces cerevisiae（出芽酵母）", "base": "https://raico-lab.github.io/pathways_viewer_sc/"},
    "sp": {"title": "Schizosaccharomyces pombe（分裂酵母）", "base": "https://raico-lab.github.io/pathways_viewer_sp/"},
}
CACHE = Path(os.environ.get("PATHWAYS_MCP_CACHE", Path.home() / ".cache" / "pathways-mcp"))

# pathways_app と同じ決まり（graph_data.py・db/vocab.py・confidence.py）
TRANSCRIPTION = "transcription"
NOT_SIGNAL_FLOW = "信号の流れではない"
FEEDBACK = "フィードバック（下流から上流への作用）"
CONF_ORDER = "ABCDU"
CONF_LABELS = {"A": "文献で確認（PubMed で PMID と要旨を確認）", "B": "個別実験（BioGRID 低スループット・YEASTRACT+ の DNA 結合と発現・GO 注釈など）",
               "C": "網羅的な実験だけ", "D": "推定だけ（破壊株データ）", "U": "根拠の書式なし"}
DEFAULT_EFFECT = {"activation": "activate", "inhibition": "inhibit"}
PMID = re.compile(r"PMID:\s*(\d+)")
COMPLEX_MARK = re.compile(r"複合体 (.+?)（(上流|下流)）として")
MAX_DEPTH = 4
PATH_CAP = 300


def confidence(evidence: str) -> str:
    if evidence.startswith("文献で確認"):
        return "A"
    found = []
    if "BioGRID" in evidence:
        found.append("C" if "網羅的な実験だけ" in evidence else "B")
    if "YEASTRACT" in evidence or "SGD GO 注釈" in evidence or "GO-CAM" in evidence:
        found.append("B")
    if "PomBase GO 注釈" in evidence:
        found.append("C" if "網羅的な実験だけ" in evidence else "B")
    if "破壊株データ" in evidence:
        found.append("D")
    return min(found, key=CONF_ORDER.index) if found else "U"


def unknown_reason(evidence: str) -> str:
    if NOT_SIGNAL_FLOW in evidence:
        return "not_signal_flow"
    if "出典で作用が食い違う" in evidence or "出典で食い違う" in evidence:
        return "sources_conflict"
    if "activator と inhibitor の両方の報告あり" in evidence:
        return "both_reported"
    return "no_record"


# ---------------------------------------------------------------- DB の取得

def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": f"pathways-mcp/{SERVER_VERSION}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def locate_db(species: str) -> tuple[Path, str]:
    """(DB のパス, 取り先の説明)。"""
    local = os.environ.get(f"PATHWAYS_DB_{species.upper()}")
    if local:
        return Path(local).expanduser(), f"local file {local}"
    folder = CACHE / species
    db, meta_file = folder / "pathways.db", folder / "meta.json"
    meta = json.loads(meta_file.read_text()) if meta_file.exists() else {}
    base = SPECIES[species]["base"]
    try:
        manifest = json.loads(_get(base + "manifest.json"))
        if manifest.get("sha256") != meta.get("sha256") or not db.exists():
            raw = _get(base + manifest.get("url", "data/pathways.db.gz"))
            data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            if manifest.get("sha256") and hashlib.sha256(data).hexdigest() != manifest["sha256"]:
                raise ValueError("downloaded DB does not match manifest sha256")
            folder.mkdir(parents=True, exist_ok=True)
            tmp = db.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(db)
            meta = {"sha256": manifest.get("sha256"), "data_version": manifest.get("data_version", ""),
                    "notes": manifest.get("notes", "")}
            meta_file.write_text(json.dumps(meta, ensure_ascii=False))
    except Exception as e:  # つながらないときは置いてあるものを使う
        if not db.exists():
            raise RuntimeError(f"cannot download the {species} DB from {base}: {e}") from e
        print(f"[pathways-mcp] using cached DB ({e})", file=sys.stderr)
    return db, f"{base} (data_version {meta.get('data_version', '?')})"


# ---------------------------------------------------------------- 地図

class Network:
    def __init__(self, species: str):
        self.species = species
        path, self.source = locate_db(species)
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        self.genes = {r["id"]: dict(r) for r in con.execute(
            "select id, gene_name, standard_name, protein_properties, description from proteins")}
        self.by_name: dict[str, int] = {}
        for gid, g in self.genes.items():
            for key in (g["standard_name"], g["gene_name"]):   # 遺伝子名を系統名より優先する
                if key:
                    self.by_name[key.upper()] = gid
        self.complexes: dict[int, list[str]] = defaultdict(list)
        self.paralogs: dict[int, list[str]] = defaultdict(list)
        for r in con.execute("select c.name, c.is_complex, c.source, m.protein_id from category_members m "
                             "join categories c on c.id = m.category_id"):
            if r["is_complex"]:
                self.complexes[r["protein_id"]].append(r["name"])
            elif r["source"] == "パラログ":
                self.paralogs[r["protein_id"]].append(r["name"])
        self.edges: list[dict] = []
        for r in con.execute("select * from interactions"):
            ev = r["evidence"] or ""
            effect = r["effect"] if r["effect"] in ("activate", "inhibit", "none") else DEFAULT_EFFECT.get(r["interaction_type"], "none")
            e = {"source": r["source_id"], "target": r["target_id"], "type": r["interaction_type"], "effect": effect,
                 "confidence": confidence(ev), "pmids": list(dict.fromkeys(PMID.findall(ev))),
                 "signal_flow": NOT_SIGNAL_FLOW not in ev, "feedback": FEEDBACK in ev,
                 "indirect": "間接の作用" in ev, "evidence": ev}
            m = COMPLEX_MARK.search(ev)
            if m:
                e["as_complex"] = f"{m.group(1)} ({'upstream' if m.group(2) == '上流' else 'downstream'})"
            if effect == "none":
                e["unknown_reason"] = unknown_reason(ev)
            for col in ("conditions", "site", "partner", "evidence_kind", "necessity", "redundant_with", "strength", "layer", "timing"):
                if r[col]:
                    e[col] = r[col]
            self.edges.append(e)
        self.out: dict[int, list[dict]] = defaultdict(list)
        self.inc: dict[int, list[dict]] = defaultdict(list)
        for e in self.edges:
            if e["source"] != e["target"]:
                self.out[e["source"]].append(e)
                self.inc[e["target"]].append(e)
        con.close()

    def name(self, gid: int) -> str:
        return self.genes[gid]["gene_name"]

    def resolve(self, name: str) -> int:
        gid = self.by_name.get(str(name).strip().upper())
        if gid is None:
            raise ToolError(f"gene not found: {name!r}. Use find_genes to search.")
        return gid


_networks: dict[str, Network] = {}


def network(species: str | None) -> Network:
    sp = (species or "sc").lower()
    if sp not in SPECIES:
        raise ToolError(f"species must be one of {sorted(SPECIES)}")
    if sp not in _networks:
        _networks[sp] = Network(sp)
    return _networks[sp]


class ToolError(Exception):
    pass


# ---------------------------------------------------------------- 絞り込みと作用の掛け合わせ

def edge_filter(args: dict):
    min_conf = str(args.get("min_confidence") or "U").upper()
    if min_conf not in CONF_ORDER:
        raise ToolError("min_confidence must be one of A, B, C, D, U")
    allowed = set(CONF_ORDER[:CONF_ORDER.index(min_conf) + 1])
    types = set(args.get("types") or [])
    exclude = set(args.get("exclude_types") or [])
    if args.get("include_transcription", True) is False:
        exclude.add(TRANSCRIPTION)
    effects = set(args.get("effects") or [])
    with_non_flow = bool(args.get("include_non_signal_flow", False))

    def ok(e: dict) -> bool:
        return (e["confidence"] in allowed and (not types or e["type"] in types) and e["type"] not in exclude
                and (not effects or e["effect"] in effects) and (with_non_flow or e["signal_flow"]))
    return ok


def step_sign(edges: list[dict]) -> str:
    """同じ組の関係の作用 → "+"・"-"・"?"。"""
    effects = {e["effect"] for e in edges}
    if effects == {"activate"}:
        return "+"
    if effects == {"inhibit"}:
        return "-"
    return "?"


def compose(a: str, b: str) -> str:
    if "?" in (a, b):
        return "?"
    return "+" if a == b else "-"


SIGN_WORD = {"+": "activate", "-": "inhibit", "?": "unknown"}


def compact(e: dict, net: Network) -> dict:
    d = {"type": e["type"], "effect": e["effect"], "confidence": e["confidence"]}
    for k in ("pmids", "indirect", "feedback", "as_complex", "unknown_reason", "conditions", "site", "layer", "timing", "necessity"):
        if e.get(k):
            d[k] = e[k]
    return d


def step_text(net: Network, a: int, b: int, edges: list[dict], upstream: bool) -> str:
    rel = ",".join(sorted({f"{e['type']}:{e['effect']}:{e['confidence']}" for e in edges}))
    return f"{net.name(b)} -[{rel}]-> {net.name(a)}" if upstream else f"{net.name(a)} -[{rel}]-> {net.name(b)}"


# ---------------------------------------------------------------- 道具

def t_info(args):
    net = network(args.get("species"))
    by_conf = defaultdict(int)
    by_type = defaultdict(int)
    for e in net.edges:
        by_conf[e["confidence"]] += 1
        by_type[e["type"]] += 1
    return {
        "species": SPECIES[net.species]["title"], "source": net.source,
        "genes": len(net.genes), "relations": len(net.edges),
        "relations_by_confidence": {k: by_conf[k] for k in CONF_ORDER},
        "relations_by_type": dict(sorted(by_type.items(), key=lambda x: -x[1])),
        "confidence_levels": CONF_LABELS,
        "effect": "activate = promotes, inhibit = suppresses, none = sign unknown. Unknown-sign relations are treated as "
                  "possibly either and are traversed with the same weight as signed ones.",
        "path_sign": "The sign of a path is the product of its steps; any unknown step makes the path unknown. "
                     "A pair with both activate and inhibit records counts as unknown.",
        "default_traversal": "Relations marked as not signal flow (e.g. reverse phosphotransfer) are skipped unless "
                             "include_non_signal_flow is true. Transcriptional regulation is included unless "
                             "include_transcription is false (the viewer's map draws it separately).",
        "fields": {
            "pmids": "PubMed IDs found in the evidence", "indirect": "the paper describes the effect as indirect",
            "feedback": "literature-confirmed feedback from downstream to upstream",
            "as_complex": "the paper names only the complex (e.g. TORC1); expanded to member genes",
            "evidence": "full evidence text (Japanese; source databases, dates, summaries written by the curator, conditions)",
            "conditions/site/partner/evidence_kind/necessity/redundant_with/strength/layer/timing":
                "details curated from the literature (docs/curation/literature_fields.md)"},
        "license": "Data from public databases and literature curation; see DATA_LICENSES.md in Raico-lab/pathways_viewer_sc.",
    }


def t_find_genes(args):
    net = network(args.get("species"))
    q = str(args.get("query", "")).strip().upper()
    if not q:
        raise ToolError("query is required")
    limit = int(args.get("limit", 30))
    hits = []
    for gid, g in net.genes.items():
        names = (g["gene_name"].upper(), g["standard_name"].upper())
        rank = 0 if q in names else 1 if any(n.startswith(q) for n in names) else 2 if q in g["description"].upper() else None
        if rank is not None:
            hits.append((rank, g["gene_name"], gid))
    hits.sort()
    return {"total": len(hits), "genes": [
        {"gene": net.name(gid), "systematic": net.genes[gid]["standard_name"], "description": net.genes[gid]["description"][:200]}
        for _, _, gid in hits[:limit]]}


def t_gene(args):
    net = network(args.get("species"))
    gid = net.resolve(args.get("gene"))
    g = net.genes[gid]
    return {"gene": g["gene_name"], "systematic": g["standard_name"], "status": g["protein_properties"],
            "description": g["description"], "complexes": sorted(net.complexes.get(gid, [])),
            "paralog_groups": sorted(net.paralogs.get(gid, [])),
            "direct_downstream_genes": len({e["target"] for e in net.out.get(gid, [])}),
            "direct_upstream_genes": len({e["source"] for e in net.inc.get(gid, [])}),
            "relations_out": len(net.out.get(gid, [])), "relations_in": len(net.inc.get(gid, []))}


def t_relations(args):
    net = network(args.get("species"))
    gid = net.resolve(args.get("gene"))
    upstream = args.get("direction", "downstream") == "upstream"
    ok = edge_filter({**args, "include_non_signal_flow": args.get("include_non_signal_flow", True)})
    with_ev = bool(args.get("include_evidence", True))
    rows = []
    for e in (net.inc if upstream else net.out).get(gid, []):
        if not ok(e):
            continue
        d = {"source": net.name(e["source"]), "target": net.name(e["target"])}
        d.update({k: v for k, v in e.items() if k not in ("source", "target") and (with_ev or k != "evidence")})
        rows.append(d)
    rows.sort(key=lambda d: (CONF_ORDER.index(d["confidence"]), d["target" if not upstream else "source"], d["type"]))
    return {"gene": net.name(gid), "direction": "upstream" if upstream else "downstream",
            "relations": len(rows), "partners": len({r["source" if upstream else "target"] for r in rows}), "rows": rows}


def t_downstream(args):
    net = network(args.get("species"))
    start = net.resolve(args.get("gene"))
    upstream = args.get("direction", "downstream") == "upstream"
    depth = max(1, min(int(args.get("depth", 2)), MAX_DEPTH))
    ok = edge_filter(args)
    step = net.inc if upstream else net.out
    other = "source" if upstream else "target"

    def neighbors(n: int) -> dict[int, list[dict]]:
        nb: dict[int, list[dict]] = defaultdict(list)
        for e in step.get(n, []):
            if ok(e):
                nb[e[other]].append(e)
        return nb

    # 層ごとに、最短の経路の本数を作用の向き別に数える（経路を列挙しないので、ハブを通っても終わる）
    dist = {start: 0}
    counts: dict[int, dict[str, int]] = {start: {"+": 1}}
    pred: dict[int, tuple[int, list[dict]]] = {}
    direct: dict[int, list[dict]] = {}
    frontier = [start]
    for d in range(1, depth + 1):
        nxt: dict[int, dict[str, int]] = {}
        for n in frontier:
            for m, edges in neighbors(n).items():
                if m in dist:
                    continue
                s = step_sign(edges)
                c = nxt.setdefault(m, defaultdict(int))
                for sign, k in counts[n].items():
                    c[compose(sign, s)] += k
                pred.setdefault(m, (n, edges))
                if d == 1:
                    direct[m] = edges
        for m, c in nxt.items():
            dist[m] = d
            counts[m] = dict(c)
        frontier = list(nxt)
        if not frontier:
            break

    def example(m: int) -> list[str]:
        out = []
        while m != start:
            p, edges = pred[m]
            out.append(step_text(net, p, m, edges, upstream))
            m = p
        return out[::-1]

    rows = []
    for m, d in dist.items():
        if m == start:
            continue
        c = counts[m]
        signs = {k for k, v in c.items() if v}
        net_effect = "activate" if signs == {"+"} else "inhibit" if signs == {"-"} else "either"
        row = {"gene": net.name(m), "distance": d, "net_effect": net_effect,
               "shortest_paths": {SIGN_WORD[k]: v for k, v in sorted(c.items())}}
        if d == 1:
            row["relations"] = [compact(e, net) for e in direct[m]]
        else:
            row["example_path"] = example(m)
        rows.append(row)
    rows.sort(key=lambda r: (r["distance"], r["gene"]))
    want = set(args.get("net_effects") or [])
    if want:
        rows = [r for r in rows if r["net_effect"] in want]
    limit = int(args.get("limit", 500))
    by_dist = defaultdict(int)
    for r in rows:
        by_dist[r["distance"]] += 1
    return {"gene": net.name(start), "direction": "upstream" if upstream else "downstream", "depth": depth,
            "total": len(rows), "by_distance": dict(by_dist), "truncated": len(rows) > limit, "genes": rows[:limit]}


def t_paths(args):
    net = network(args.get("species"))
    s, t = net.resolve(args.get("source")), net.resolve(args.get("target"))
    max_depth = max(1, min(int(args.get("max_depth", 3)), MAX_DEPTH))
    cap = min(int(args.get("limit", 100)), PATH_CAP)
    ok = edge_filter(args)
    out: dict[int, dict[int, list[dict]]] = {}

    def nb(n: int) -> dict[int, list[dict]]:
        if n not in out:
            d: dict[int, list[dict]] = defaultdict(list)
            for e in net.out.get(n, []):
                if ok(e):
                    d[e["target"]].append(e)
            out[n] = d
        return out[n]

    # 終点から逆向きの段数（届かない枝を早く切る）
    back = {t: 0}
    frontier = [t]
    for d in range(1, max_depth + 1):
        nxt = []
        for n in frontier:
            for e in net.inc.get(n, []):
                if ok(e) and e["source"] not in back:
                    back[e["source"]] = d
                    nxt.append(e["source"])
        frontier = nxt
    found: list[list[int]] = []
    total = 0

    def dfs(path: list[int]):
        nonlocal total
        n = path[-1]
        if n == t:
            total += 1
            if len(found) < cap:
                found.append(list(path))
            return
        if len(path) - 1 >= max_depth:
            return
        for m in nb(n):
            if m not in path and back.get(m, 99) <= max_depth - len(path):
                path.append(m)
                dfs(path)
                path.pop()
                if total >= 20000:
                    return

    if s != t:
        dfs([s])
    rows = []
    for p in found:
        sign = "+"
        steps = []
        for a, b in zip(p, p[1:]):
            edges = nb(a)[b]
            sign = compose(sign, step_sign(edges))
            steps.append({"from": net.name(a), "to": net.name(b), "relations": [compact(e, net) for e in edges]})
        rows.append({"genes": [net.name(x) for x in p], "length": len(p) - 1, "net_effect": SIGN_WORD[sign], "steps": steps})
    rows.sort(key=lambda r: (r["length"], r["genes"]))
    return {"source": net.name(s), "target": net.name(t), "max_depth": max_depth, "total": total,
            "truncated": total > len(rows), "paths": rows}


# ---------------------------------------------------------------- 道具の定義

SPECIES_ARG = {"type": "string", "enum": sorted(SPECIES), "default": "sc",
               "description": "sc = S. cerevisiae (budding yeast), sp = S. pombe (fission yeast)"}
FILTER_ARGS = {
    "min_confidence": {"type": "string", "enum": list(CONF_ORDER), "default": "U",
                       "description": "Lowest confidence to use. A = literature-confirmed, B = small-scale experiment, "
                                      "C = high-throughput only, D = inferred only, U = all"},
    "types": {"type": "array", "items": {"type": "string"},
              "description": "Only these relation types (e.g. phosphorylation, transcription, activation, inhibition, binding)"},
    "exclude_types": {"type": "array", "items": {"type": "string"}, "description": "Skip these relation types"},
    "effects": {"type": "array", "items": {"type": "string", "enum": ["activate", "inhibit", "none"]},
                "description": "Only relations with these effects (none = sign unknown)"},
    "include_transcription": {"type": "boolean", "default": True, "description": "Traverse transcriptional regulation"},
    "include_non_signal_flow": {"type": "boolean", "default": False,
                                "description": "Also use relations marked as not signal flow (e.g. reverse phosphotransfer)"},
}
TOOLS = [
    ("info", t_info, "Data version, counts and the meaning of fields, confidence levels and effect signs. Call once first.",
     {"species": SPECIES_ARG}, []),
    ("find_genes", t_find_genes, "Search genes by standard name, systematic name or a word in the description.",
     {"query": {"type": "string"}, "limit": {"type": "integer", "default": 30}, "species": SPECIES_ARG}, ["query"]),
    ("gene", t_gene, "Description, complexes, paralog groups and the number of direct upstream/downstream genes of one gene.",
     {"gene": {"type": "string", "description": "Standard or systematic name, e.g. TOR1 or YJR066W"}, "species": SPECIES_ARG},
     ["gene"]),
    ("relations", t_relations,
     "All direct relations from (downstream) or to (upstream) one gene, with type, effect, confidence, PMIDs, "
     "conditions, sites and the evidence text. Includes non-signal-flow relations unless include_non_signal_flow is false.",
     {"gene": {"type": "string"}, "direction": {"type": "string", "enum": ["downstream", "upstream"], "default": "downstream"},
      "include_evidence": {"type": "boolean", "default": True, "description": "Include the full evidence text (Japanese)"},
      **FILTER_ARGS, "species": SPECIES_ARG}, ["gene"]),
    ("downstream", t_downstream,
     "Every gene reachable downstream (or upstream) within depth steps. For each gene: shortest distance, the number of "
     "shortest paths by composed sign (activate / inhibit / unknown), net_effect (activate, inhibit, or either), the "
     "direct relations for distance 1 and one example path otherwise. Does not enumerate paths, so hubs are fine.",
     {"gene": {"type": "string"}, "depth": {"type": "integer", "minimum": 1, "maximum": MAX_DEPTH, "default": 2},
      "direction": {"type": "string", "enum": ["downstream", "upstream"], "default": "downstream"},
      "net_effects": {"type": "array", "items": {"type": "string", "enum": ["activate", "inhibit", "either"]},
                      "description": "Only return genes with these net effects"},
      "limit": {"type": "integer", "default": 500}, **FILTER_ARGS, "species": SPECIES_ARG}, ["gene"]),
    ("paths", t_paths,
     "Directed simple paths from source to target up to max_depth steps, with every step's relations and the composed sign.",
     {"source": {"type": "string"}, "target": {"type": "string"},
      "max_depth": {"type": "integer", "minimum": 1, "maximum": MAX_DEPTH, "default": 3},
      "limit": {"type": "integer", "default": 100, "maximum": PATH_CAP}, **FILTER_ARGS, "species": SPECIES_ARG},
     ["source", "target"]),
]
HANDLERS = {name: fn for name, fn, *_ in TOOLS}


def tool_list():
    return [{"name": name, "description": desc,
             "inputSchema": {"type": "object", "properties": props, "required": req}}
            for name, _, desc, props, req in TOOLS]


# ---------------------------------------------------------------- MCP（JSON-RPC、1 行 1 メッセージ）

def handle(msg: dict):
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:   # 通知には返さない
        return None
    if method == "initialize":
        result = {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-06-18"),
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                  "instructions": "Signaling and transcriptional regulation network of budding (sc) and fission (sp) "
                                  "yeast from Pathways Viewer. Call info first for field meanings. Unknown-sign "
                                  "relations may act either way."}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tool_list()}
    elif method == "tools/call":
        params = msg.get("params", {})
        fn = HANDLERS.get(params.get("name"))
        if fn is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {params.get('name')}"}}
        try:
            data = fn(params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}
        except (ToolError, RuntimeError, ValueError) as e:
            result = {"content": [{"type": "text", "text": str(e)}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        reply = handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
