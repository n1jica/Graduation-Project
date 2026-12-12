import re
from pathlib import Path

from pypdf import PdfReader

from ..config import input_files


class Literature:
    def __init__(self, root: Path):
        self.fragments = {}
        for path in input_files(root, "related_work"):
            ext = path.suffix.lower()
            if ext == ".pdf":
                pages = [(page.extract_text() or "") for page in PdfReader(path).pages]
            elif ext in {".md", ".txt"}:
                pages = [path.read_text(encoding="utf-8")]
            else:
                continue
            name = path.relative_to(root / "related_work").as_posix()
            for page, text in enumerate(pages, 1):
                for start in range(0, len(text), 1600):
                    key = f"{name}#{page}:{start // 1600 + 1}"
                    fragment = text[start:start + 1600]
                    if fragment.strip():
                        self.fragments[key] = fragment

    def build_seed_report(self, llm) -> str:
        if not self.fragments:
            raise ValueError("No local literature text extracted")
        first = {}
        for key, text in self.fragments.items():
            first.setdefault(key.rsplit("#", 1)[0], f"[{key}] {text}")
        return llm.ask("literature", "Summarize background and methods from these local "
                       "excerpts only. Cite their exact source IDs.\n" + "\n".join(first.values()))

    def search(self, query: str) -> str:
        if "target_study" in query.casefold() or ".." in Path(query).parts:
            raise PermissionError(query)
        if re.fullmatch(r".+#\d+(?::\d+)?", query):
            keys = [k for k in self.fragments if k == query or k.startswith(query + ":")]
        else:
            terms = set(re.findall(r"\w+", query.casefold()))
            scores = {key: sum(term in text.casefold() for term in terms)
                      for key, text in self.fragments.items()}
            keys = sorted((k for k in scores if scores[k]), key=scores.get, reverse=True)[:4]
        return "\n".join(f"[{k}] {self.fragments[k]}" for k in keys) or "No local matches."
