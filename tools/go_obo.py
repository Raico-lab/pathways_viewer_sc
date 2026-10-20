"""GO の用語（go-basic.obo）の名前と is_a の階層を読む。raw_data/GO/go-basic.obo（CC BY 4.0）。"""
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OBO = ROOT / "raw_data" / "GO" / "go-basic.obo"


class GO:
    def __init__(self, path: Path = OBO):
        self.names: dict[str, str] = {}
        self.is_a: dict[str, list[str]] = {}
        self.replaced: dict[str, str] = {}
        cur = None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line == "[Term]":
                cur = None
            elif line.startswith("id: GO:"):
                cur = line[4:]
                self.is_a[cur] = []
            elif cur and line.startswith("name: "):
                self.names[cur] = line[6:]
            elif cur and line.startswith("is_a: "):
                self.is_a[cur].append(line[6:].split(" ")[0])
            elif cur and line.startswith("replaced_by: "):
                self.replaced[cur] = line[13:].strip()
            elif cur and line.startswith("alt_id: "):
                self.replaced.setdefault(line[8:].strip(), cur)

    def resolve(self, term: str) -> str:
        return self.replaced.get(term, term) if term not in self.names else term

    @lru_cache(maxsize=None)
    def ancestors(self, term: str) -> frozenset:
        """term 自身と、is_a でたどれる上位の用語。"""
        out, stack = {term}, [term]
        while stack:
            for parent in self.is_a.get(stack.pop(), []):
                if parent not in out:
                    out.add(parent)
                    stack.append(parent)
        return frozenset(out)

    def name(self, term: str) -> str:
        return self.names.get(term, "")
