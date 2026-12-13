import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from .config import checked_path


def write(root: Path, name: str, content: str | dict):
    path = checked_path(root, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, dict):
        content = json.dumps(content, ensure_ascii=False, indent=2)
    path.write_text(content + "\n", encoding="utf-8")


def checkpoint(root: Path, r: int, q: int, **entry):
    base = f"da_auto_trace/round_{r:02d}/query_{q:02d}"
    write(root, base + ".json", {"round": r, "query": q, **entry})
    write(root, base + ".md", "\n\n".join(f"## {k}\n{v}" for k, v in entry.items()))


def summary(root, cfg, llm, start):
    write(root, "da_auto_trace/run_summary.json", {
        "config": asdict(cfg), "usage": dict(llm.usage),
        "cost_usd": sum(item["cost_usd"] for item in llm.usage.values()),
        "elapsed_sec": perf_counter() - start,
    })
