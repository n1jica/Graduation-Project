import re

PROTOCOL = """Return only 1-3 exact, unique SEARCH/REPLACE blocks, applied in order.
Preserve whitespace. Do not include fences, commentary or a full rewrite.
<<<<<<< SEARCH
exact original lines
=======
replacement lines
>>>>>>> REPLACE"""

_FENCE = re.compile(r"\A```[a-zA-Z0-9_-]*[ \t]*\r?\n(.*?)\r?\n```[ \t]*\Z", re.S)


def apply_patch(source: str, response: str) -> str:
    if match := _FENCE.fullmatch(response.strip()):
        response = match[1]
    start, divider, end = "<<<<<<< SEARCH", "=======", ">>>>>>> REPLACE"
    lines = iter(response.splitlines(keepends=True))

    def until(marker):
        body = []
        for line in lines:
            token = line.rstrip("\r\n")
            if token == marker:
                text = "".join(body)
                return text.removesuffix("\n").removesuffix("\r")
            if token in (start, divider, end):
                raise ValueError(f"Expected {marker}, got {token}")
            body.append(line)
        raise ValueError(f"Incomplete block: missing {marker}")

    blocks = 0
    for line in lines:
        if not line.strip():
            continue
        if line.rstrip("\r\n") != start:
            raise ValueError(f"Expected {start}")
        blocks += 1
        if blocks > 3:
            raise ValueError("At most 3 SEARCH/REPLACE blocks allowed")
        old, new = until(divider), until(end)
        if not old.strip():
            raise ValueError("Empty SEARCH")
        pos = source.find(old)
        if pos < 0:
            raise ValueError(f"SEARCH not found: {old!r}")
        if source.find(old, pos + 1) >= 0:
            raise ValueError(f"Ambiguous SEARCH: {old!r}")
        source = source.replace(old, new, 1)
    if not blocks:
        raise ValueError("Missing SEARCH/REPLACE block")
    return source
