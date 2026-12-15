import json
import re
from pathlib import Path
from time import perf_counter

from .checkpoint import checkpoint, load_prior_summary, summary, write
from .config import Config, checked_path, input_files
from .llm import LLM
from .memory import update_memory
from .reviewer import review
from .tools.executor import execute_with_status
from .tools.literature import Literature


PROTOCOL = (
    "Give a brief rationale and exactly one action: "
    "<literature>keywords or file.pdf#page:fragment</literature>, "
    "<execution>concise natural-language analysis request (do NOT write full Python code here; "
    "the execution agent writes the code)</execution>, "
    "or <<STOP>> to end this round. "
    "Local background contains only brief excerpts. Before choosing a domain model, physical "
    "or statistical formula, key feature or baseline, verify missing details in the local catalog "
    "using <literature>keywords</literature> or <literature>paper.pdf#page</literature>. "
    "Note: report/report.md is generated automatically after all rounds finish; during a round only "
    "gather evidence, run analyses, and save PNG plots to report/images/. "
    "Stop immediately after the closing tag and NEVER simulate Observation: output."
)
DIRECTOR_STOP = ["\nObservation:", "Observation:"]
NO_TOOLS = (
    "You have NO tools in this step. Output plain Markdown text only; "
    "NEVER output <tool_calls>, <invoke>, <execution>, or <literature> tags."
)
BAD_TOOL_TAG = re.compile(r"<(?:tool_calls|invoke)\b", re.I)
ACTION = re.compile(
    r"<<STOP>>|<STOP>|<(literature|execution)>((?:(?!</?(?:literature|execution)>).)*?)</\1>",
    re.S,
)


def clean_instructions(text: str) -> str:
    cleaned = re.sub(r"(?ms)^##[ \t]+Execution Protocol\b.*?(?=^##[ \t]+|\Z)", "", text)
    cleaned = re.sub(r"(?m)^Now proceed step by step.*$", "", cleaned)
    return cleaned.strip()


def _ask_plain(llm, role: str, prompt: str) -> str:
    full = f"{prompt}\n\n{NO_TOOLS}"
    reply = llm.ask(role, full)
    if BAD_TOOL_TAG.search(reply):
        reply = llm.ask(role, f"{full}\nInvalid output contained tool XML. Rewrite as plain text only.")
        if BAD_TOOL_TAG.search(reply):
            raise ValueError(f"Unexpected tool markup from {role}: {reply[:200]}")
    return reply


def _parse_with_span(text: str) -> tuple[str, str, int]:
    for match in ACTION.finditer(text):
        if match[0] in {"<<STOP>>", "<STOP>"}:
            return "stop", "", match.end()
        if match[2].strip():
            return match[1], match[2].strip(), match.end()
    raise ValueError(f"Invalid Director action: {text}")


def parse_action(text: str) -> tuple[str, str]:
    tool, query, _ = _parse_with_span(text)
    return tool, query


def direct(llm, prompt):
    reply = llm.ask("director", prompt, stop=DIRECTOR_STOP)
    try:
        tool, query, end = _parse_with_span(reply)
    except ValueError:
        reply = llm.ask(
            "director",
            f"{prompt}\nInvalid response: {reply}\nCorrect format. {PROTOCOL}",
            stop=DIRECTOR_STOP,
        )
        tool, query, end = _parse_with_span(reply)
    return reply[:end].strip(), tool, query


def analyze(root, cfg, llm, request, r, q):
    active = checked_path(root, "outputs/_procedural_active.md")
    guide = active.read_text(encoding="utf-8") if active.exists() else ""
    files = [p.relative_to(root).as_posix() for p in input_files(root, "data")]
    prompt = f"""Return only a complete standalone Python script, no Markdown.
Working directory is the workspace. Read local inputs only. No network or subprocesses.
Write ONLY to outputs/ and report/images/ (NEVER create or write files in code/; this script is already saved in code/ automatically).
Keep the script concise (<300 lines), focused on this single request, and use n_jobs=1. Save plots as PNG. Print key results. Seed: {cfg.seed}.
Previous executions (details in outputs/_procedural_passive.md):
{guide}
Data: {files}
Request: {request}"""
    repair = ""
    for attempt in range(cfg.max_exec_repairs + 1):
        source = llm.ask("execution", prompt + repair)
        source = re.sub(r"^```(?:python)?\s*|\s*```$", "", source)
        suffix = f"_fix{attempt}" if attempt else ""
        rc, obs = execute_with_status(root, cfg, source, r, q, suffix=suffix)
        if rc is None:
            return obs
        if rc == 0:
            return f"[Auto-repaired after {attempt} attempt(s)]\n{obs}" if attempt else obs
        if attempt == cfg.max_exec_repairs:
            return f"[Execution failed after {1 + attempt} attempts]\n{obs}"
        repair = f"""
Fix only the error while preserving the entire original analysis. Never silently drop
requested features, invent fallback results or fabricate data to bypass the error.
Failed script:
{source}
Observation:
{obs[-4000:]}
Return only the complete corrected standalone Python script, no Markdown."""


def _load_round_entries(root: Path, r: int) -> tuple[list[str], int, bool]:
    folder = checked_path(root, f"da_auto_trace/round_{r:02d}")
    if not folder.is_dir():
        return [], 1, False
    entries = []
    last_q = 0
    stopped = False
    for path in sorted(folder.glob("query_*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        last_q = int(entry["query"])
        if entry.get("tool") == "stop":
            stopped = True
            break
        block = f"{entry['director']}\nObservation:\n{entry.get('observation', '')}"
        if entry.get("review"):
            block += f"\nReview:\n{entry['review']}"
        entries.append(block)
    return entries, last_q + 1, stopped


def run_round(root, cfg, llm, papers, r, context, resume: bool = False):
    entries, start_q, stopped = _load_round_entries(root, r) if resume else ([], 1, False)
    history = list(entries)
    if not stopped:
        for q in range(start_q, cfg.max_queries_per_round + 1):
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

    return _ask_plain(
        llm,
        "round_report",
        f"{context}\nWrite a concise Markdown round report. Preserve exact numbers, citations, "
        "limitations, and null results. Prefix conclusions with 'Conclusion'. Do not invent results.\n"
        + "\n".join(history),
    )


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
    report = _ask_plain(llm, "report", f"""{instructions}
Write a Markdown paper with ## Method, ## Results and ## Discussion.
Reference the analysis scripts {scripts}. Use Markdown images ![caption](images/name.png)
from this list only: {sorted(images)}. Cite evidence from the empirical memory:
{memory}""")
    for name, pat in [
        ("Method", r"^#{1,6}[ \t]+(?:\d+(?:\.\d+)*\.?[ \t]+)?(?:methods?|methodology)\b"),
        ("Results", r"^#{1,6}[ \t]+(?:\d+(?:\.\d+)*\.?[ \t]+)?results?\b"),
        ("Discussion", r"^#{1,6}[ \t]+(?:\d+(?:\.\d+)*\.?[ \t]+)?(?:discussion|conclusions?)\b"),
    ]:
        if not re.search(pat, report, re.I | re.M):
            raise ValueError(f"Missing {name} heading")
    links = {link.removeprefix("./") for link in re.findall(r"!\[[^\]]*\]\(([^)]*)\)", report)}
    if not links or not links <= images:
        raise ValueError(f"Expected existing PNG references, got {links}")
    write(root, "report/report.md", report)


def run(root: Path, cfg: Config, llm: LLM, resume: bool = False):
    start = perf_counter()
    root = root.resolve(strict=True)
    prior_elapsed = load_prior_summary(root, llm) if resume else 0.0
    instructions = clean_instructions(checked_path(root, "INSTRUCTIONS.md").read_text(encoding="utf-8"))
    papers = Literature(root)
    try:
        seed_path = checked_path(root, "da_auto_trace/literature_seed.md")
        if resume and seed_path.is_file():
            seed = seed_path.read_text(encoding="utf-8").strip()
        else:
            seed = papers.build_seed_report(llm)
            write(root, "da_auto_trace/literature_seed.md", seed)
        memory = ""
        for r in range(0 if cfg.enable_exploratory_round else 1, cfg.max_rounds + 1):
            folder = f"da_auto_trace/round_{r:02d}"
            mem_path = checked_path(root, folder + "/memory_after.md")
            if resume and mem_path.is_file():
                memory = mem_path.read_text(encoding="utf-8").strip()
                continue
            context = (f"{instructions}\nLocal background (brief excerpts only):\n{seed}"
                       f"\nLocal literature catalog:\n{papers.catalog()}\nEmpirical memory:\n{memory}")
            if r >= 1:
                context += ("\nFlag missing model, formula, feature or baseline details for "
                            "verification with <literature> during this round before analysis.")
            goal_path = checked_path(root, folder + "/goal.md")
            round_dir = checked_path(root, folder)
            if resume and goal_path.is_file():
                goal = goal_path.read_text(encoding="utf-8").strip()
            elif resume and round_dir.is_dir() and any(round_dir.glob("query_*.json")):
                goal = "Continue and finish the in-progress hypothesis from the saved queries below."
            elif r == 0:
                goal = (
                    "Explore data schemas, target distributions, and key correlations cleanly "
                    "(usually 3-5 queries), then output <<STOP>> so hypothesis-driven modeling rounds can begin."
                )
            else:
                goal = _ask_plain(
                    llm,
                    "hypothesis",
                    f"{context}\nPropose one new testable scientific/modeling hypothesis grounded in the data and local literature.",
                )
            write(root, folder + "/goal.md", goal)
            report_path = checked_path(root, folder + "/round_report.md")
            if resume and report_path.is_file():
                report = report_path.read_text(encoding="utf-8").strip()
            else:
                report = run_round(root, cfg, llm, papers, r, f"{context}\nRound {r}: {goal}", resume=resume)
                write(root, folder + "/round_report.md", report)
            memory = update_memory(memory, report, llm)
            write(root, folder + "/memory_after.md", memory)
        final_report(root, llm, instructions, memory)
    finally:
        summary(root, cfg, llm, start, prior_elapsed=prior_elapsed, resumed=resume)
