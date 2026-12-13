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


def load_prior_summary(root: Path, llm) -> float:
    path = checked_path(root, "da_auto_trace/run_summary.json")
    if not path.is_file():
        return 0.0
    data = json.loads(path.read_text(encoding="utf-8"))
    for role, stats in data.get("usage", {}).items():
        rec = llm.usage[role]
        if "model" in stats:
            rec["model"] = stats["model"]
        rec["prompt_tokens"] += int(stats.get("prompt_tokens", 0))
        rec["completion_tokens"] += int(stats.get("completion_tokens", 0))
        rec["cost_usd"] += float(stats.get("cost_usd", 0.0))
    return float(data.get("elapsed_sec", 0.0))


def summary(root, cfg, llm, start, prior_elapsed: float = 0.0, resumed: bool = False):
    write(root, "da_auto_trace/run_summary.json", {
        "config": asdict(cfg), "usage": dict(llm.usage),
        "cost_usd": sum(item["cost_usd"] for item in llm.usage.values()),
        "elapsed_sec": prior_elapsed + (perf_counter() - start),
        "resumed": resumed,
    })
