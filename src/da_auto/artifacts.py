import csv
import json
import struct
from itertools import islice
from pathlib import Path

from .config import checked_path


TABLES = {".csv", ".tsv", ".xlsx"}


def load_attempts(root: Path) -> list[dict]:
    trace = checked_path(root, "da_auto_trace")
    paths = trace.glob("round_*/attempts/*.json")
    return [json.loads(checked_path(root, p).read_text(encoding="utf-8"))
            for p in sorted(paths, key=lambda p: p.stem)]


def internal(path: Path) -> bool:
    return any(part.lower().startswith(("_procedural_", "target_study"))
               or part.lower() in {".mpl", "_score.json", "checklist.json"} for part in path.parts)


def succeeded(attempt: dict) -> bool:
    return attempt["returncode"] == 0 and not attempt.get("error")


def trusted_artifacts(root: Path, attempts: list[dict]) -> tuple[dict[str, dict], dict[str, dict]]:
    tables, images = {}, {}
    for attempt in attempts:
        for name in attempt["changed"]:
            path = Path(name)
            if internal(path):
                continue
            if path.is_relative_to("outputs") and path.suffix.lower() in TABLES:
                index = tables
            elif path.parent == Path("report/images") and path.suffix.lower() == ".png":
                index = images
            else:
                continue
            index.pop(name, None)
            if succeeded(attempt) and checked_path(root, name).is_file():
                index[name] = attempt
    return tables, images


def _csv_evidence(path: Path) -> str:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, [])
        shown = sum(1 for _ in islice(reader, 5))
        lines = reader.line_num
        rows = shown + sum(1 for _ in reader)
        file.seek(0)
        if rows <= 20 and path.stat().st_size <= 4000:
            return file.read()
        preview = "".join(islice(file, lines))
        return f"{rows} rows x {len(header)} columns [preview: first {shown} rows]\n{preview}"


def build_report_evidence(root: Path, attempts: list[dict], *,
                          retrieved_lit: list[str] | None = None, max_chars: int = 16000) -> str:
    tables, images = trusted_artifacts(root, attempts)
    figures, results = [], []
    for name, attempt in images.items():
        with checked_path(root, name).open("rb") as file:
            header = file.read(24)
        if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
            raise ValueError(f"Invalid PNG: {name}")
        w, h = struct.unpack(">II", header[16:])
        related = [p for p, writer in tables.items() if writer is attempt]
        caption = attempt.get("stdout_figures", {}).get(name.removeprefix("report/"), "")
        figures.append(f"{name} {w}x{h} via {attempt['script']} | request: {attempt['request']} "
                       f"| outputs: {related} | self-reported caption: {caption}")
    for name, attempt in reversed(tables.items()):
        if name.lower().endswith(".csv"):
            results.append(f"{name} via {attempt['script']}\n{_csv_evidence(checked_path(root, name))}")
    sections = [*figures, *results, *(retrieved_lit or [])]
    # Keep short items whole, then share the remaining space across longer sources.
    remaining = max_chars - max(0, len(sections) - 1)
    marker = "\n[TRUNCATED: evidence]"
    shortest_first = sorted(range(len(sections)), key=lambda i: len(sections[i]))
    for n, i in enumerate(shortest_first):
        budget = max(0, remaining // (len(sections) - n))
        if len(sections[i]) > budget:
            sections[i] = sections[i][:max(0, budget - len(marker))] + marker[:budget]
        remaining -= len(sections[i])
    return "\n".join(sections)[:max_chars]
