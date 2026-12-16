import re


def _partition(text):
    active, superseded = [], set()
    title = ""
    for line in text.splitlines():
        if line.startswith("## "):
            title = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", line[3:].strip()).rstrip(":").casefold()
            if title in {"superseded results", "failed or unresolved attempts"}:
                active.append("Limitation: " + title + " excluded from current evidence.")
                continue
        if title == "superseded results":
            superseded.add(line.strip().lstrip("-* "))
        elif title != "failed or unresolved attempts":
            active.append(line)
    return active, superseded


def update_memory(previous: str, report: str, llm) -> str:
    current, superseded = _partition(report)
    prior, _ = _partition(previous)
    prior = [line for line in prior if line.strip().lstrip("-* ") not in superseded]
    merged = "\n".join(dict.fromkeys(prior + current))
    keep, notes = [], []
    for line in merged.splitlines():
        if re.search(r"\d|conclusion|finding|^Limitation:|null result|negative result|结论|发现", line, re.I):
            keep.append(line)
        elif line.strip():
            notes.append(line)
    compressed = ""
    if notes:
        compressed = llm.ask("memory", "Shorten these notes without adding facts. Keep caveats "
                             "and conclusions. Remove only redundancy. Use plain lines or '- ' "
                             "bullets, no numbered lists or digits.\n" + "\n".join(notes))
        keep.append(compressed)
    memory = "\n".join(keep)
    _validate_numbers(merged, memory, compressed)
    return memory


def _validate_numbers(merged: str, memory: str, compressed: str):
    numbers = r"[-+]?\d+(?:\.\d+)?(?:[Ee][-+]?\d+)?%?"
    orig_nums = set(re.findall(numbers, merged))
    mem_nums = set(re.findall(numbers, memory))
    plain = re.sub(r"^\s*\d+\.\s", "", compressed, flags=re.MULTILINE)
    if not orig_nums <= mem_nums or re.search(r"\d", plain):
        raise ValueError("Empirical memory changed numeric evidence")
