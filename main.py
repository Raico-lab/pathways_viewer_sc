"""Pathways viewer の起動スクリプト。

    python main.py                 出芽酵母版（既定）
    python main.py --species sp    分裂酵母版（data/sp/ の DB。保存先も PathwaysViewer/sp/ に分かれる）

環境変数 PATHWAYS_SPECIES=sp でも同じ（pathways_app/species.py）。
"""
import os
import sys

if "--species" in sys.argv:   # 部品を読み込む前に種を決める
    _i = sys.argv.index("--species")
    os.environ["PATHWAYS_SPECIES"] = sys.argv[_i + 1] if _i + 1 < len(sys.argv) else ""
    del sys.argv[_i:_i + 2]

# ピンチ操作でページ全体（凡例など）が拡大されないようにする。図の拡大・縮小は図の側で行う。
# 表示エンジンの初期化より前に設定する必要がある。
_flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
if "--disable-pinch" not in _flags:
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (_flags + " --disable-pinch").strip()

from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401 - QApplication より前に読み込む必要がある
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from pathways_app.ui.popup_guard import ComboPopupGuard


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("PathwaysViewer")
    # OS のダークモードに関係なく、ネットワーク図と揃えて明るい配色で表示する
    if hasattr(app.styleHints(), "setColorScheme"):
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    app.setPalette(app.style().standardPalette())
    ComboPopupGuard(app)   # 配置・色などのプルダウンが稀に開かないときに開き直す
    from pathways_app.ui.main_window import MainWindow
    window = MainWindow()
    if not window.start():
        return 0
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
