import csv
import re
from functools import lru_cache
from importlib import metadata
from itertools import islice
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from ..artifacts import TABLES, internal, trusted_artifacts
from ..config import checked_path


def installed_packages() -> dict[str, str]:
    packages = {}
    for name in ("numpy pandas scipy scikit-learn statsmodels matplotlib seaborn openpyxl "
                 "pyarrow xgboost lightgbm shap umap-learn lifelines torch sympy networkx").split():
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return packages


def _column(name, values):
    present = values.dropna()
    present = present[present != ""]
    numeric = pd.to_numeric(present, errors="coerce")
    other = present[numeric.isna()].drop_duplicates()
    samples = present[numeric.notna()].drop_duplicates().head(2).tolist()
    samples.extend(other.iloc[[0, 1, -1]].tolist() if len(other) > 3 else other.tolist())
    dtype = values.dtype if len(other) or not len(present) else numeric.dtype
    return dict(name=repr(name), dtype=str(dtype), non_null=len(present), total=len(values),
                samples=[repr(v)[:80] for v in samples])


def inspect_table(path: Path, max_sample_rows: int = 2000) -> list[dict]:
    if internal(path):
        raise PermissionError(path)
    if max_sample_rows < 1:
        raise ValueError("max_sample_rows must be positive")
    parent = next((p for p in path.parents if p.name in {"data", "outputs"}), None)
    relative = path.relative_to(parent.parent) if parent else Path(path.name)
    if parent:
        path = checked_path(parent.parent.resolve(), relative)
    ext = path.suffix.lower()
    info = dict(path=relative.as_posix(), extension=ext, size_bytes=path.stat().st_size)

    def profile(rows, sheet=None):
        raw = list(islice(rows, max_sample_rows + 2))
        sampled = len(raw) > max_sample_rows + 1
        if sampled:
            raw.pop()
        width = max(map(len, raw), default=0)
        header = list(raw[0]) if raw else []
        header.extend([None] * (width - len(header)))
        frame = pd.DataFrame(raw[1:], columns=range(width), dtype=object)
        columns = [_column(name, frame[i]) for i, name in enumerate(header)]
        return dict(**info, sheet=sheet, rows=None if sampled else len(frame), cols=width,
                    header_assumption=0, raw_preview=raw[:3], columns=columns,
                    profile="sampled" if sampled else "full", sampled_rows=len(frame))

    if ext == ".xlsx":
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            return [profile(sheet.values, sheet.title) for sheet in book]
        finally:
            book.close()
    if ext in {".csv", ".tsv"}:
        with path.open(encoding="utf-8-sig", newline="") as file:
            return [profile(csv.reader(file, delimiter="," if ext == ".csv" else "\t"))]
    return [info]


@lru_cache(maxsize=64)
def _data_profiles(path, mtime_ns, size):
    return inspect_table(path)


def _files(root, directory):
    for child in sorted(checked_path(root, directory).iterdir()):
        if internal(child.relative_to(root)):
            continue
        path = checked_path(root, child)
        if path.is_dir():
            yield from _files(root, path)
        elif path.is_file():
            yield path.relative_to(root).as_posix()


def _label(table):
    name = table["path"]
    if "columns" not in table:
        return f"{name} ({table['extension']}, {table['size_bytes']} bytes)"
    if table["sheet"] is not None:
        name += f" sheet={table['sheet']!r}"
    if table["profile"] == "sampled":
        return f"{name} profile=sampled; sampled_rows={table['sampled_rows']} cols={table['cols']}"
    return f"{name} rows={table['rows']} cols={table['cols']}"


def workspace_digest(root: Path, request: str = "", *, attempts: list[dict] | None = None,
                     max_chars: int = 8000, compact: bool = False) -> str:
    root = root.resolve(strict=True)
    outputs = []
    if attempts:
        outputs = list(reversed(trusted_artifacts(root, attempts)[0]))
    elif checked_path(root, "outputs").is_dir():
        outputs = [p for p in _files(root, "outputs") if Path(p).suffix.lower() in TABLES]
    request = request.casefold()
    terms = set(re.findall(r"[^\W_]+", request))
    ranked = []
    for name in [*outputs, *_files(root, "data")]:
        path = checked_path(root, name)
        stat = path.stat()
        profiles = (inspect_table(path) if name in outputs else
                    _data_profiles(path, stat.st_mtime_ns, stat.st_size))
        for table in profiles:
            schema = tuple(c["name"] for c in table.get("columns", []))
            words = " ".join([path.stem, table.get("sheet") or "", *schema]).casefold()
            hits = len(terms.intersection(re.findall(r"[^\W_]+", words)))
            priority = (path.name.casefold() not in request, -hits, name not in outputs)
            ranked.append((priority, schema or (name,), dict(table, path=name)))
    groups = {}
    for _, key, table in sorted(ranked, key=lambda item: item[0]):
        groups.setdefault(key, []).append(table)
    lines = ["Workspace (header_assumption=0; counts within profile):"]
    if outputs and not attempts:
        lines.append("outputs/ provenance unknown")
    details = []
    for schema, group in groups.items():
        table = group[0]
        lines.append("; ".join(map(_label, group)))
        if "columns" not in table:
            continue
        if compact:
            names = ", ".join(schema)
            lines.append(names[:220] + " [columns omitted]" if len(names) > 220 else names)
            continue
        title = "Shared schema; example profile for " if len(group) > 1 else ""
        details.append(title + _label(table) + ":")
        preview = repr(table["raw_preview"])
        details.append("raw_preview=" + (preview[:420] + " [omitted]" if len(preview) > 420 else preview))
        empty_none = 0
        for c in table["columns"]:
            if c["name"] == "None" and c["non_null"] == 0:
                empty_none += 1
                continue
            details.append(f"{c['name']} {c['dtype']} {c['non_null']}/{c['total']} "
                           f"samples={', '.join(c['samples'])}")
        if empty_none:
            details.append(f"[+{empty_none} empty unnamed column(s)]")
    text = "\n".join(lines)
    marker = "\n[OMITTED: workspace budget]"
    if details:
        # Leave room for the highest-ranked schema even with many replicate files.
        profiles = "\n" + "\n".join(details)
        limit = max(140, max_chars // 3, max_chars - len(profiles) - len(marker))
        if len(text) + len(profiles) > max_chars and len(text) > limit:
            text = text[:limit] + marker
        text += profiles
    if len(text) > max_chars:
        return text[:max(0, max_chars - len(marker))] + marker[:max_chars]
    return text
