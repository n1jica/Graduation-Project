import re


def update_memory(previous: str, report: str, llm) -> str:
    merged = "\n".join(dict.fromkeys((previous + "\n" + report).splitlines()))
    keep, notes = [], []
    for line in merged.splitlines():
        if re.search(r"\d|conclusion|finding|结论|发现", line, re.I):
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
