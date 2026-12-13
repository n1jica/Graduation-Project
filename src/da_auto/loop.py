import re
from pathlib import Path
from time import perf_counter

from .checkpoint import checkpoint, summary, write
from .config import Config, checked_path, input_files
from .llm import LLM
from .memory import update_memory
from .reviewer import review
from .tools.executor import execute
from .tools.literature import Literature


PROTOCOL = ("Give a brief rationale and exactly one action: <literature>keywords or "
            "file.pdf#page:fragment</literature>, <execution>analysis request</execution>, "
            "or <<STOP>> to end this round.")
ACTION = re.compile(r"<<STOP>>|<(literature|execution)>((?:(?!</?(?:literature|execution)>).)*?)</\1>", re.S)


def parse_action(text: str) -> tuple[str, str]:
    for match in ACTION.finditer(text):
        if match[0] == "<<STOP>>":
            return "stop", ""
        if match[2].strip():
            return match[1], match[2].strip()
    raise ValueError(f"Invalid Director action: {text}")


def direct(llm, prompt):
    reply = llm.ask("director", prompt)
    try:
        action = parse_action(reply)
    except ValueError:
        reply = llm.ask("director", f"{prompt}\nInvalid response: {reply}\nCorrect format. {PROTOCOL}")
        action = parse_action(reply)
    return reply, *action


def analyze(root, cfg, llm, request, r, q):
    active = checked_path(root, "outputs/_procedural_active.md")
    guide = active.read_text(encoding="utf-8") if active.exists() else ""
    files = [p.relative_to(root).as_posix() for p in input_files(root, "data")]
    source = llm.ask("execution", f"""Return only a standalone Python script, no Markdown.
Working directory is the workspace. Read local inputs only. No network or subprocesses.
Write only outputs/ and report/images/. Save plots as PNG. Print key results. Seed: {cfg.seed}.
Previous executions (details in outputs/_procedural_passive.md):
{guide}
Data: {files}
Request: {request}""")
    source = re.sub(r"^```(?:python)?\s*|\s*```$", "", source)
    return execute(root, cfg, source, r, q)


def run_round(root, cfg, llm, papers, r, context):
    history = []
    entries = []
    for q in range(1, cfg.max_queries_per_round + 1):
        if len(history) > 1 and sum(map(len, history)) > cfg.compact_after_chars:
            summary_text = llm.ask("compaction", "Compress past steps, preserving evidence, "
                                   "errors and source IDs.\n" + "\n".join(history[:-1]))
            history = [summary_text, history[-1]]
        prompt = (f"{context}\n{PROTOCOL}\nQuery {q}/{cfg.max_queries_per_round}. "
                  "Ensure analysis creates a PNG for the final report.\n" + "\n".join(history))
        reply, tool, query = direct(llm, prompt)
        if tool == "stop":
            checkpoint(root, r, q, director=reply, tool=tool, request=query)
            break
        if tool == "literature":
            observation = papers.search(query)
        else:
            observation = analyze(root, cfg, llm, query, r, q)
        entries.append(f"{reply}\nObservation:\n{observation}")
        feedback = review(cfg, llm, q, "\n".join(entries))
        if feedback:
            entries[-1] += f"\nReview:\n{feedback}"
        history.append(entries[-1])
        checkpoint(root, r, q, director=reply, tool=tool, request=query,
                   observation=observation, review=feedback)

    return llm.ask("round_report", f"{context}\nWrite a short round report. Preserve exact "
                   "numbers, citations, limitations and null results. Prefix conclusions "
                   "with 'Conclusion'. Do not invent results.\n" + "\n".join(history))


def final_report(root, llm, instructions, memory):
    scripts = [p.name for p in input_files(root, "code") if p.suffix == ".py"]
    images = set()
    for path in input_files(root, "report/images"):
        if path.suffix == ".png" and path.parent == root / "report/images":
            with path.open("rb") as file:
                if file.read(8) != b"\x89PNG\r\n\x1a\n":
                    raise ValueError(f"Invalid PNG: {path}")
            images.add("images/" + path.name)
    if not images:
        raise ValueError("No PNG available for the report")
    report = llm.ask("report", f"""{instructions}
Write a Markdown paper with ## Method, ## Results and ## Discussion.
Reference the analysis scripts {scripts}. Use Markdown images ![caption](images/name.png)
from this list only: {sorted(images)}. Cite evidence from the empirical memory:
{memory}""")
    for section in ("Method", "Results", "Discussion"):
        if not re.search(rf"^#{{1,6}}[ \t]+{section}s?\b", report, re.I | re.M):
            raise ValueError(f"Missing {section} heading")
    links = set(re.findall(r"!\[[^\]]*\]\(([^)]*)\)", report))
    if not links or not links <= images:
        raise ValueError(f"Expected existing PNG references, got {links}")
    write(root, "report/report.md", report)


def run(root: Path, cfg: Config, llm: LLM):
    start = perf_counter()
    root = root.resolve(strict=True)
    instructions = checked_path(root, "INSTRUCTIONS.md").read_text(encoding="utf-8")
    papers = Literature(root)
    try:
        seed = papers.build_seed_report(llm)
        memory = ""
        for r in range(0 if cfg.enable_exploratory_round else 1, cfg.max_rounds + 1):
            context = f"{instructions}\nLocal background:\n{seed}\nEmpirical memory:\n{memory}"
            goal = ("Explore data without forming a hypothesis." if r == 0 else
                    llm.ask("hypothesis", f"{context}\nPropose one new testable hypothesis."))
            report = run_round(root, cfg, llm, papers, r, f"{context}\nRound {r}: {goal}")
            folder = f"da_auto_trace/round_{r:02d}"
            write(root, folder + "/round_report.md", report)
            memory = update_memory(memory, report, llm)
            write(root, folder + "/memory_after.md", memory)
        final_report(root, llm, instructions, memory)
    finally:
        summary(root, cfg, llm, start)
