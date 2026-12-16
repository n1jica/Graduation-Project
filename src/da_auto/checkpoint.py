import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from .artifacts import load_attempts, succeeded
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
        rec["calls"] = rec.get("calls", 0) + stats.get("calls", 0)
        rec["prompt_tokens"] += int(stats.get("prompt_tokens", 0))
        rec["completion_tokens"] += int(stats.get("completion_tokens", 0))
        rec["cost_usd"] += float(stats.get("cost_usd", 0.0))
    return float(data.get("elapsed_sec", 0.0))


def load_queries(root: Path, r: int | None = None) -> list[dict]:
    folder = "round_*" if r is None else f"round_{r:02d}"
    paths = checked_path(root, "da_auto_trace").glob(f"{folder}/query_*.json")
    return [json.loads(checked_path(root, p).read_text(encoding="utf-8")) for p in sorted(paths)]


def summary(root, cfg, llm, start, prior_elapsed: float = 0.0, resumed: bool = False,
            report_evidence_chars: int = 0):
    attempts = load_attempts(root)
    first = [a for a in attempts if not a.get("repair")]
    repairs = [a for a in attempts if a.get("repair")]
    # Invalid patches spend a repair call without starting a new script.
    repair_calls = llm.usage.get("execution_repair", {}).get("calls", 0)
    if resumed:
        prior = checked_path(root, "da_auto_trace/run_summary.json")
        if prior.is_file():
            metrics = json.loads(prior.read_text(encoding="utf-8")).get("metrics", {})
            report_evidence_chars += metrics.get("report_evidence_chars", 0)
    metrics = dict(
        execution_attempts=len(attempts),
        execution_first_pass_rate=sum(map(succeeded, first)) / max(1, len(first)),
        repair_success_rate=sum(map(succeeded, repairs)) / max(1, len(repairs), repair_calls),
        failed_attempts_with_outputs=sum(not succeeded(a) and bool(a["changed"]) for a in attempts),
        literature_queries=sum(q["tool"] == "literature" for q in load_queries(root)),
        report_evidence_chars=report_evidence_chars,
    )
    write(root, "da_auto_trace/run_summary.json", {
        "metrics": metrics,
        "config": asdict(cfg), "usage": dict(llm.usage),
        "cost_usd": sum(item["cost_usd"] for item in llm.usage.values()),
        "elapsed_sec": prior_elapsed + (perf_counter() - start),
        "resumed": resumed,
    })
