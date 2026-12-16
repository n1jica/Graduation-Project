import math
import re
from collections import Counter
from pathlib import Path, PurePosixPath, PureWindowsPath

from pypdf import PdfReader

from ..config import input_files


def _tokens(text):
    return re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", text.casefold())


class Literature:
    def __init__(self, root: Path):
        root = root.resolve(strict=True)
        self.fragments = {}
        self.documents = {}
        self.pages: dict[str, list[str]] = {}
        for path in input_files(root, "related_work"):
            ext = path.suffix.lower()
            if ext == ".pdf":
                pages = [(page.extract_text() or "") for page in PdfReader(path).pages]
            elif ext in {".md", ".txt"}:
                pages = [path.read_text(encoding="utf-8")]
            else:
                continue
            name = path.relative_to(root / "related_work").as_posix()
            self.pages[name] = pages
            self.documents[name] = []
            for page, text in enumerate(pages, 1):
                for start in range(0, len(text), 1600):
                    key = f"{name}#{page}:{start // 1600 + 1}"
                    fragment = text[start:start + 1600]
                    if fragment.strip():
                        self.fragments[key] = fragment
                        self.documents[name].append(key)

        self.counts = {key: Counter(_tokens(text)) for key, text in self.fragments.items()}
        n = len(self.counts)
        df = Counter(term for counts in self.counts.values() for term in counts)
        self.idf = {term: math.log1p((n - freq + 0.5) / (freq + 0.5))
                    for term, freq in df.items()}
        avg = sum(counts.total() for counts in self.counts.values()) / max(n, 1)
        self.length_ratio = {k: counts.total() / (avg or 1) for k, counts in self.counts.items()}

    def _rank(self, query):
        k1, b = 1.5, 0.75
        terms = sorted(set(_tokens(query)) & self.idf.keys())
        hits = []
        for key, counts in self.counts.items():
            norm = k1 * (1 - b + b * self.length_ratio[key])
            score = sum(self.idf[t] * counts[t] * (k1 + 1) / (counts[t] + norm)
                        for t in terms if t in counts)
            if score:
                hits.append((key, score))
        return sorted(hits, key=lambda hit: hit[1], reverse=True)

    def catalog(self) -> str:
        lines = []
        for name, keys in sorted(self.documents.items()):
            pages = {key.rsplit(":", 1)[0] for key in keys}
            lines.append(f"{name}: {len(pages)} nonempty pages, {len(keys)} fragments")
        return "\n".join(lines)

    def build_seed_report(self, llm) -> str:
        if not self.fragments:
            raise ValueError("No local literature text extracted")
        first = [keys[0] for keys in self.documents.values() if keys]
        prompt = ("Summarize background and methods from these local excerpts only. Cite exact "
                  "source IDs. State that full methods, formulas and baseline details require "
                  "in-round <literature> searches.\nLocal catalog:\n" + self.catalog() + "\nExcerpts:")
        remaining = 12000 - len(prompt) - sum(len(key) + 4 for key in first)
        if remaining < len(first):
            raise ValueError("Literature catalog and first excerpts exceed seed budget")
        for i, key in enumerate(first):
            text = self.fragments[key][:remaining // (len(first) - i)]
            prompt += f"\n[{key}] {text}"
            remaining -= len(text)

        added = Counter()
        seen = {(key.rsplit("#", 1)[0], self.fragments[key].strip()) for key in first}
        for key, _ in self._rank("method model algorithm equation baseline metric evaluation experiment"):
            name = key.rsplit("#", 1)[0]
            identity = (name, self.fragments[key].strip())
            if identity in seen or added[name] >= 2:
                continue
            excerpt = f"\n[{key}] {self.fragments[key]}"
            if len(excerpt) <= remaining:
                prompt += excerpt
                remaining -= len(excerpt)
                added[name] += 1
                seen.add(identity)
        return llm.ask("literature", prompt)

    def read_pages(self, name: str, start: int, end: int, *, max_chars: int = 12000) -> str:
        if name not in self.pages:
            raise PermissionError(f"Outside local catalog: {name}")
        pages = self.pages[name]
        if not 1 <= start <= end <= len(pages):
            return "No local matches."
        result = ""
        for n in range(start, end + 1):
            result += ("\n" if result else "") + f"[{name}#{n}] {pages[n - 1]}"
            if len(result) > max_chars:
                marker = f"\n[TRUNCATED: {name}#{start}-{end}]"
                return result[:max(0, max_chars - len(marker))] + marker[:max_chars]
        return result

    def search(self, query: str, top_k: int = 5) -> str:
        if ("target_study" in query.casefold()
                or ".." in PurePosixPath(query).parts
                or ".." in PureWindowsPath(query).parts):
            raise PermissionError(query)
        if match := re.fullmatch(r"(.+)#(\d+)(?:-(\d+))?", query):
            if match[1] not in self.pages:
                return "No local matches."
            return self.read_pages(match[1], int(match[2]), int(match[3] or match[2]))
        if re.fullmatch(r".+#\d+:\d+", query):
            return f"[{query}] {self.fragments[query]}" if query in self.fragments else "No local matches."
        return "\n".join(f"[{k}] (bm25={score:.4f}) {self.fragments[k]}"
                         for k, score in self._rank(query)[:max(0, top_k)]) or "No local matches."
