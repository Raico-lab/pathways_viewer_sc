"""ブラウザ版（GitHub Pages に置く静的なファイル一式）を web_dist/ に作る。

ブラウザの中の Python（Pyodide）で、デスクトップ版と同じ pathways_app のコードを動かす。PyQt6 の代わりに、
webapp/shim/PyQt6/ の互換層（Qt の部品を HTML で作る）を読み込ませる。

作るもの（web_dist/）:
- index.html・boot.js・qt.css: 読み込みの画面と、Pyodide を起動する JavaScript
- app.zip: pathways_app の .py・互換層・networkx・data/ の小さいファイル（Pyodide の中で /app に展開する）
- data/*.db.gz: 地図の DB と発現の DB（GitHub Pages は 1 ファイル 100MB まで。圧縮して置き、ブラウザで展開する）
- pathways_app/web/: 地図のページ（表示枠ごとに iframe で開く。qrc:// の qwebchannel.js は互換のものに差し替える）
- version.json: 版（ファイルの取り直しの判定に使う）

使い方: python tools/build_web.py            （web_dist/ を作る）
        python tools/build_web.py --species sp   （分裂酵母版。data/sp/ のデータを data/sp/ に入れ、version.json の species で起動時に種を決める）
        python tools/build_web.py --serve    （作ってから http://localhost:8765/ で開けるようにする）
公開は tools/publish_web.py。
"""
import argparse
import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web_dist"
WEBAPP = ROOT / "webapp"
BIG_DATA = ("pathways.db", "expression.db")   # 圧縮して別に置く
SMALL_DATA_SUFFIXES = (".csv", ".tsv", ".json")


def _networkx_dir() -> Path:
    import networkx
    return Path(networkx.__file__).resolve().parent


def _add_tree(zf: zipfile.ZipFile, src: Path, arc: str) -> None:
    for path in sorted(src.rglob("*")):
        if path.is_dir() or "__pycache__" in path.parts or path.suffix in (".pyc",):
            continue
        if any(part.startswith(".") for part in path.relative_to(src).parts):
            continue
        zf.write(path, f"{arc}/{path.relative_to(src).as_posix()}")


def build_app_zip(dest: Path, species: str = "sc") -> None:
    from pathways_app import species as species_mod
    sub = species_mod.SPECIES[species].data_subdir
    data_dir = ROOT.joinpath("data", *sub)
    arc = "/".join(("data",) + sub)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        # pathways_app の Python（地図のページ pathways_app/web/ は iframe で開くので zip には入れない）
        for path in sorted((ROOT / "pathways_app").rglob("*.py")):
            if "__pycache__" not in path.parts:
                zf.write(path, path.relative_to(ROOT).as_posix())
        _add_tree(zf, WEBAPP / "shim", "shim")
        # networkx は純 Python。Pyodide の networkx は matplotlib などを一緒に読み込むので、手元のものを入れる
        nx = _networkx_dir()
        for path in sorted(nx.rglob("*.py")):
            rel = path.relative_to(nx.parent)
            if "__pycache__" in rel.parts or "tests" in rel.parts:
                continue
            zf.write(path, f"site/{rel.as_posix()}")
        for path in sorted(data_dir.iterdir()):
            if path.name == "server.json":
                # ブラウザ版は開くたびに最新の DB を読むので、サーバーとの照らし合わせはしない
                zf.writestr(f"{arc}/server.json", json.dumps({"base_url": ""}))
            elif path.suffix in SMALL_DATA_SUFFIXES:
                zf.write(path, f"{arc}/{path.name}")
        # 英語の訳の辞書（pathways_app/i18n.py が読む）
        for path in sorted((ROOT / "data" / "i18n" / "en").glob("*.json")):
            zf.write(path, f"data/i18n/en/{path.name}")


def _bust(html: str, folder: Path, names) -> str:
    """html の中の names への参照に、中身から作った ?v= を付ける。"""
    for name in names:
        tag = hashlib.sha256((folder / name).read_bytes()).hexdigest()[:10]
        for attr in ("src", "href"):
            html = html.replace(f'{attr}="{name}"', f'{attr}="{name}?v={tag}"')
    return html


def build(out: Path = OUT, species: str = "sc") -> dict:
    sys.path.insert(0, str(ROOT))
    from pathways_app import species as species_mod
    data_dir = ROOT.joinpath("data", *species_mod.SPECIES[species].data_subdir)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir()
    for name in ("index.html", "boot.js", "qt.css"):
        shutil.copy2(WEBAPP / name, out / name)
    # 読み込みの画面の JS・CSS も、中身が変わったら取り直させる
    index = (out / "index.html").read_text(encoding="utf-8")
    (out / "index.html").write_text(_bust(index, out, ("boot.js", "qt.css")), encoding="utf-8")
    # GPLv3 の本文・ほかの部品とデータの利用条件も置く（公開先の一番上。ソースの場所は「このアプリについて」で案内する）
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "DATA_LICENSES.md"):
        shutil.copy2(ROOT / name, out / name)
    shutil.copytree(ROOT / "licenses", out / "licenses")   # 同梱するデータ・部品のライセンスの全文（BioGRID の MIT など）
    build_app_zip(out / "app.zip", species)
    (out / "data").mkdir()
    sizes = {}
    for name in BIG_DATA:
        src = data_dir / name
        if not src.exists():   # 分裂酵母版には発現の DB がまだない
            continue
        raw = src.read_bytes()
        with gzip.open(out / "data" / f"{name}.gz", "wb", compresslevel=9) as f:
            f.write(raw)
        sizes[name] = len(raw)
    # 地図のページ（表示枠ごとの iframe）。Qt の qwebchannel.js は互換のものに差し替える
    web = out / "pathways_app" / "web"
    shutil.copytree(ROOT / "pathways_app" / "web", web, ignore=shutil.ignore_patterns(".*"))
    html = (web / "network.html").read_text(encoding="utf-8")
    html = html.replace("qrc:///qtwebchannel/qwebchannel.js", "qwebchannel.js")
    # 地図のページの JS・CSS は、中身が変わったら取り直させる（ブラウザが古いものを覚えていると、Python 側と食い違う）
    shutil.copy2(WEBAPP / "qwebchannel.js", web / "qwebchannel.js")
    html = _bust(html, web, ("network.js", "router.js", "network.css", "qwebchannel.js"))
    (web / "network.html").write_text(html, encoding="utf-8")
    (out / ".nojekyll").write_text("")

    digest = hashlib.sha256()
    for path in sorted(out.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(out).as_posix().encode())
            digest.update(path.read_bytes())
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = ""
    version = {"version": digest.hexdigest()[:12], "commit": commit, "species": species,
               "built_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "sizes": sizes}
    # 公開先（デスクトップアプリのタブのダウンロードの URL に使う）。版と大きさは tools/publish_web.py が足す
    version.update(site_info(species))
    (out / "version.json").write_text(json.dumps(version, ensure_ascii=False, indent=1), encoding="utf-8")
    return version


def site_info(species: str = "sc") -> dict:
    """公開先（webapp/site.json）。分裂酵母版は "species" の中の sp の項（repo）で、転送元（legacy_repo）はない。"""
    site = json.loads((WEBAPP / "site.json").read_text(encoding="utf-8"))
    per_species = site.pop("species", {})
    if species != "sc":
        site.pop("legacy_repo", None)
        site.update(per_species.get(species, {}))
    return site


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--serve", action="store_true", help="作ってから http://localhost:8765/ で開けるようにする")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--species", default="sc", choices=("sc", "sp"))
    args = parser.parse_args()
    version = build(species=args.species)
    total = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"web_dist/ を作りました: 版 {version['version']}（{total / 1e6:.1f} MB）")
    if args.serve:
        import functools
        import http.server
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(OUT))
        print(f"http://localhost:{args.port}/ で開けます（Ctrl+C で止める）")
        http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
