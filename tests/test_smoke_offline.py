import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from da_auto.config import load_config
from da_auto.llm import LLM
from da_auto.loop import analyze, clean_instructions, direct, final_report, parse_action, run
from da_auto.memory import _validate_numbers, update_memory
from da_auto.tools.executor import execute
from da_auto.tools.literature import Literature


CONFIG = Path(__file__).parents[1] / "configs/da_auto_default.yaml"


def make_workspace(root):
    (root / "INSTRUCTIONS.md").write_text("Describe the sample mean.", encoding="utf-8")
    (root / "data").mkdir()
    (root / "data/sample.csv").write_text("x\n2\n5\n", encoding="utf-8")
    (root / "related_work").mkdir()
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    font = DictionaryObject({NameObject(k): NameObject(v) for k, v in
                             [("/Type", "/Font"), ("/Subtype", "/Type1"), ("/BaseFont", "/Helvetica")]})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 100 Td (Arithmetic mean for samples) Tj ET")
    page[NameObject("/Contents")] = stream
    writer.write(root / "related_work/paper.pdf")


@pytest.fixture
def workspace(tmp_path):
    make_workspace(tmp_path)
    return tmp_path


PLOT = """import csv
import matplotlib.pyplot as plt
with open('data/sample.csv') as f:
    values = [int(row['x']) for row in csv.DictReader(f)]
print('mean =', sum(values) / len(values))
plt.plot(values)
plt.savefig('report/images/mean.png')
"""


class Stub:
    def __init__(self, actions):
        self.chat = self.completions = self
        self.actions = iter(actions)
        self.calls = []

    def create(self, messages, **kwargs):
        role = messages[0]["content"].split()[-1]
        prompt = messages[1]["content"]
        self.calls.append((role, prompt))
        if role == "director":
            text = next(self.actions)
        else:
            text = {
                "literature": "Background [paper.pdf#1:1]",
                "hypothesis": "Test if the mean exceeds zero.",
                "execution": PLOT,
                "reviewer": "Discuss sample size.",
                "compaction": "Earlier evidence [paper.pdf#1:1]",
                "round_report": "Small sample.\nConclusion: mean = 3.5, n = 2.",
                "memory": "Small sample.",
                "report": "## Method\nAverage.\n## Results\n3.5\n![Mean](images/mean.png)\n"
                          "## Discussion\nSmall sample.",
            }[role]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                               usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5))


def test_smoke_offline(workspace):
    cfg = replace(load_config(CONFIG), max_rounds=1, max_queries_per_round=3,
                  compact_after_chars=10, enable_text_reviewer=True, review_every_n_queries=2)
    stub = Stub(["Inspect. <literature>arithmetic</literature>",
                 "<execution>Compute mean and plot.</execution>", "<<STOP>>",
                 "<literature>paper.pdf#1</literature>", "<<STOP>>"])
    run(workspace, cfg, LLM(cfg, stub))
    assert "Arithmetic mean" in stub.calls[0][1]
    prompts = [p for role, p in stub.calls if role == "director"]
    assert "Discuss sample size." in prompts[2] and "mean = 3.5" in prompts[2]
    assert "Inspect." not in prompts[3] and "n = 2" in prompts[3]
    assert "paper.pdf: 1 nonempty" in prompts[3] and "<literature>keywords" in prompts[3]
    trace = workspace / "da_auto_trace"
    for r, count in enumerate([3, 2]):
        folder = trace / f"round_{r:02d}"
        for q in range(1, count + 1):
            base = folder / f"query_{q:02d}"
            assert base.with_suffix(".md").stat().st_size
            entry = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
            assert entry["query"] == q
            if q == 1:
                assert entry["request"] in {"arithmetic", "paper.pdf#1"}
                assert "Arithmetic mean" in entry["observation"]
            if entry["tool"] == "execution":
                assert "returncode=0" in entry["observation"]
                assert "mean = 3.5" in entry["observation"]
        for name in ("round_report.md", "memory_after.md"):
            assert "3.5" in (folder / name).read_text(encoding="utf-8")
    stats = json.loads((trace / "run_summary.json").read_text(encoding="utf-8"))
    assert stats["usage"]["director"]["prompt_tokens"] == 50
    assert stats["usage"]["reviewer"]["completion_tokens"] == 5
    assert stats["usage"]["compaction"]["model"] == cfg.memory_model
    assert stats["cost_usd"] > 0 and stats["config"]["seed"] == cfg.seed
    assert (workspace / "code/r00_q02.py").is_file()
    for kind in ("active", "passive"):
        assert "r00_q02.py" in (workspace / f"outputs/_procedural_{kind}.md").read_text()
    assert "![Mean](images/mean.png)" in (workspace / "report/report.md").read_text()
    with Image.open(workspace / "report/images/mean.png") as image:
        assert image.format == "PNG"
        image.verify()


def test_xml():
    assert parse_action("Think <unknown/> <literature> a </literature><execution>b</execution>") == (
        "literature", "a")
    assert parse_action("<execution> </execution><<STOP>>") == ("stop", "")
    assert parse_action("Done.\n<STOP>") == ("stop", "")
    cfg = load_config(CONFIG)
    assert direct(LLM(cfg, Stub(["bad", "<<STOP>>"])), "plan")[1] == "stop"
    hallucinated = ("Rationale.\n<execution>Compute stats.</execution>\n"
                    "Observation:\nFAKE R^2=0.99\nreport/report.md written")
    seen_kwargs = []
    stub_h = Stub([hallucinated])
    orig_create = stub_h.create

    def capture_create(**kwargs):
        seen_kwargs.append(kwargs)
        return orig_create(**kwargs)

    stub_h.create = capture_create
    reply, tool, query = direct(LLM(cfg, stub_h), "plan")
    assert (tool, query) == ("execution", "Compute stats.")
    assert reply.endswith("</execution>") and "FAKE" not in reply and "Observation:" not in reply
    assert seen_kwargs[0]["stop"] == ["\nObservation:", "Observation:"]
    stub = Stub(["bad", "<execution>oops</literature>", "<<STOP>>"])
    with pytest.raises(ValueError, match="Invalid Director"):
        direct(LLM(cfg, stub), "plan")
    assert len(stub.calls) == 2


def test_missing_report_image(workspace):
    cfg = load_config(CONFIG)
    (workspace / "code").mkdir()
    images = workspace / "report/images"
    images.mkdir(parents=True)
    Image.new("RGB", (8, 8)).save(images / "other.png")
    with pytest.raises(ValueError, match="existing PNG"):
        final_report(workspace, LLM(cfg, Stub([])), "Compute mean.", "mean = 3.5")
    assert not (workspace / "report/report.md").exists()


@pytest.mark.parametrize("source", [
    "open('../outside', 'w')",
    "open('target_study/answer.txt')",
    "open('data/sample.csv', 'w')",
    "from pathlib import Path\nPath('related_work/paper.pdf').unlink()",
    "import os\nos.replace('data/sample.csv', 'outputs/stolen.csv')",
], ids=["parent", "hidden", "overwrite", "delete", "rename"])
def test_path_guard(workspace, source):
    with pytest.raises(PermissionError):
        execute(workspace, load_config(CONFIG), source, 1, 1)
    assert not (workspace / "code/r01_q01.py").exists()


def test_dynamic_paths(workspace):
    cfg = load_config(CONFIG)
    for source in ["name = 'target_' + 'study'\nopen(name + '/answer.txt')",
                   "name = 'data/sample.csv'\nopen(name, 'w')",
                   "from pathlib import Path\np = Path('related_work/paper.pdf')\np.unlink()"]:
        with pytest.raises(PermissionError, match="DA_AUTO_DENIED"):
            execute(workspace, cfg, source, 1, 1)
    assert (workspace / "data/sample.csv").read_text() == "x\n2\n5\n"
    assert "Arithmetic mean" in Literature(workspace).search("paper.pdf#1:1")


def test_absolute_write(workspace):
    outside = workspace.parent / "outside.csv"
    with pytest.raises(PermissionError):
        execute(workspace, load_config(CONFIG), f"open({str(outside)!r}, 'w')", 1, 1)
    assert not outside.exists()


def test_execution_failures(workspace):
    cfg = replace(load_config(CONFIG), execution_timeout_sec=1)
    result = execute(workspace, cfg, "raise KeyError('missing')", 1, 1)
    assert "returncode=1" in result and "KeyError: 'missing'" in result
    result = execute(workspace, cfg, "import time\ntime.sleep(5)", 1, 2)
    assert "TimeoutExpired" in result and "returncode=None" in result


def test_clean_instructions_and_plain_guard():
    raw = (
        "## Role\nResearch.\n## Execution Protocol\nStrictly Forbidden: no tool call.\n"
        "---\n## Workspace\nSave report/report.md.\nNow proceed step by step with tool calls.\n"
    )
    cleaned = clean_instructions(raw)
    assert "Execution Protocol" not in cleaned and "Strictly Forbidden" not in cleaned
    assert "## Role" in cleaned and "## Workspace" in cleaned and "Now proceed" not in cleaned


def test_resume_from_incomplete_round(workspace):
    cfg = replace(load_config(CONFIG), max_rounds=1, max_queries_per_round=3)

    class FailOnRound1Query2(Stub):
        def create(self, messages, **kwargs):
            role = messages[0]["content"].split()[-1]
            prompt = messages[1]["content"]
            if role == "director" and "Round 1:" in prompt and "Query 2/3" in prompt:
                raise RuntimeError("402 Insufficient Balance")
            return super().create(messages, **kwargs)

    stub1 = FailOnRound1Query2([
        "<execution>Compute mean and plot.</execution>", "<<STOP>>",
        "<literature>arithmetic</literature>",
    ])
    with pytest.raises(RuntimeError, match="402"):
        run(workspace, cfg, LLM(cfg, stub1))
    assert (workspace / "da_auto_trace/round_00/memory_after.md").is_file()
    assert (workspace / "da_auto_trace/round_01/query_01.json").is_file()
    assert not (workspace / "da_auto_trace/round_01/query_02.json").exists()
    prior_cost = json.loads((workspace / "da_auto_trace/run_summary.json").read_text())["cost_usd"]

    stub2 = Stub(["<<STOP>>"])
    run(workspace, cfg, LLM(cfg, stub2), resume=True)
    roles = [role for role, _ in stub2.calls]
    assert "literature" not in roles and "hypothesis" not in roles and "execution" not in roles
    assert roles.count("director") == 1
    assert (workspace / "da_auto_trace/round_01/query_02.json").is_file()
    assert (workspace / "report/report.md").is_file()
    final_stats = json.loads((workspace / "da_auto_trace/run_summary.json").read_text())
    assert final_stats["resumed"] is True and final_stats["cost_usd"] > prior_cost


def test_config_and_literature(workspace):
    cfg = load_config(CONFIG)
    assert not cfg.enable_text_reviewer
    with pytest.raises(NotImplementedError):
        replace(cfg, allow_online_literature=True)
    with pytest.raises(ValueError):
        load_config(workspace / "INSTRUCTIONS.md")
    for ext in ("md", "txt"):
        (workspace / f"related_work/note.{ext}").write_text("control group", encoding="utf-8")
    hits = Literature(workspace).search("control")
    assert "note.md#1:1" in hits and "note.txt#1:1" in hits


def test_scientific_execution(workspace):
    cfg = load_config(CONFIG)
    source = r"""import os, sys
import pandas as pd
from scipy.stats import tmean
from sklearn.ensemble import RandomForestRegressor

with open(os.devnull, 'wb') as sink:
    sink.write(b'discard')
with open(os.devnull, 'rb') as sink:
    assert sink.read() == b''
if os.name == 'nt':
    open('NuL', 'wb').close()
    open(r'\\.\NuL', 'wb').close()
df = pd.read_csv('data/sample.csv')
model = RandomForestRegressor(n_estimators=2, random_state=42).fit(df[['x']], df.x)
df['prediction'] = model.predict(df[['x']])
df.to_excel('outputs/result.xlsx', engine='openpyxl', index=False)
print('mean =', tmean(pd.read_excel('outputs/result.xlsx', engine='openpyxl').x))
sys.stdout.buffer.write(b'out\xff')
sys.stderr.buffer.write(b'err\xff')
"""
    result = execute(workspace, cfg, source, 1, 1)
    assert "returncode=0" in result and "mean = 3.5" in result
    assert "out\ufffd" in result and "err\ufffd" in result
    with pytest.raises(PermissionError, match="DA_AUTO_DENIED"):
        execute(workspace, cfg, r"""import sys
sys.stderr.buffer.write(b'err\xff')
name = 'data/sample.csv'
open(name, 'w')
""", 1, 2)
    loky_res = execute(workspace, cfg, r"""from joblib.externals.loky.backend.context import _count_physical_cores
print('cores =', _count_physical_cores()[0])
""", 1, 3)
    assert "returncode=0" in loky_res and "cores = not found" in loky_res
    with pytest.raises(PermissionError, match="DA_AUTO_DENIED"):
        execute(workspace, cfg, "import subprocess\nsubprocess.run(['python', '-c', '1'])", 1, 4)


def test_blank_first_page(workspace):
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=200)
    writer.append(workspace / "related_work/paper.pdf")
    writer.write(workspace / "related_work/blank-first.pdf")
    literature = Literature(workspace)
    prompt = literature.build_seed_report(SimpleNamespace(ask=lambda role, text: text))
    assert "[blank-first.pdf#2:1] Arithmetic mean" in prompt
    assert "[paper.pdf#1:1] Arithmetic mean" in prompt
    assert "blank-first.pdf#1:" not in prompt


def test_memory_numbers():
    evidence = "mean = 3.5, n = 2"
    notes = "Small sample.\nCheck assumptions."
    llm = SimpleNamespace(ask=lambda role, text: "1. Small sample.\n2. Check assumptions.")
    assert evidence in update_memory(evidence, notes, llm)
    for reply in ("1. Mean = 4.5", "1. SD = 3.5"):
        llm.ask = lambda role, text: reply
        with pytest.raises(ValueError, match="changed numeric evidence"):
            update_memory(evidence, notes, llm)
    with pytest.raises(ValueError, match="changed numeric evidence"):
        _validate_numbers(evidence, "n = 2", "")


def test_hybrid_config_and_cost(monkeypatch, tmp_path):
    for key in ("API_BASE", "DIRECTOR_MODEL", "EXECUTION_MODEL", "MEMORY_MODEL"):
        monkeypatch.setenv("AGENT_" + key, "env-" + key)
    cfg = load_config(CONFIG.with_name("da_auto_deepseek_hybrid.yaml"))
    assert cfg.api_base == "https://api.deepseek.com"
    assert cfg.director_model == "deepseek-v4-pro"
    assert cfg.execution_model == cfg.memory_model == "deepseek-chat"
    legacy = tmp_path / "legacy.yaml"
    lines = CONFIG.read_text().splitlines()
    legacy.write_text("api_base:\nmemory_model: ''\n" + "\n".join(
        line for line in lines[4:] if not line.startswith("max_exec_repairs:")
    ))
    old = load_config(legacy)
    assert old.api_base == "env-API_BASE" and old.memory_model == "env-MEMORY_MODEL"
    assert old.director_model == "env-DIRECTOR_MODEL" and old.execution_model == "env-EXECUTION_MODEL"
    assert old.max_exec_repairs == 2 and old.model_prices == {}

    cfg = replace(cfg, memory_model="other",
                  model_prices={"deepseek-chat": {"prompt": 1, "completion": 3}})
    assert type(cfg.model_prices["deepseek-chat"]["prompt"]) is float
    llm = LLM(cfg, Stub(["<<STOP>>"]))
    for role in ("director", "hypothesis", "reviewer", "round_report", "report",
                 "execution", "memory", "compaction", "literature"):
        llm.ask(role, "test")
        record = llm.usage[role]
        if role == "execution":
            assert record["model"] == "deepseek-chat"
            assert record["cost_usd"] == pytest.approx(25 / 1e6)
        else:
            assert record["model"] == ("other" if role in {"memory", "compaction", "literature"}
                                       else "deepseek-v4-pro")
            assert record["cost_usd"] == pytest.approx(16.5 / 1e6)


def test_invalid_repair_and_prices():
    cfg = load_config(CONFIG)
    for value in (-1, 1.5, True, None):
        with pytest.raises(ValueError, match="max_exec_repairs"):
            replace(cfg, max_exec_repairs=value)
    for rates in (None, {}, {"prompt": 1}, {"prompt": -1, "completion": 0},
                  {"prompt": 1, "completion": "2"}, {"prompt": True, "completion": 1}):
        with pytest.raises(ValueError, match="model_prices"):
            replace(cfg, model_prices={"model": rates})


def test_bm25_and_seed(workspace):
    chunks = ["Intro 黏附", "method for comparison", "method method model",
              "algorithm equation", "unrelated"]
    (workspace / "related_work/a.txt").write_text(
        "".join(chunk.ljust(1600) for chunk in chunks), encoding="utf-8")
    papers = Literature(workspace)
    assert papers.catalog().startswith("a.txt: 1 nonempty pages, 5 fragments")
    hit = papers.search("METHOD", top_k=1)
    assert hit.startswith("[a.txt#1:3] (bm25=") and "#1:2" not in hit
    assert "Intro" in papers.search("黏")
    assert papers.search("meth") == "No local matches."
    assert "bm25=" not in papers.search("a.txt#1:3")
    assert papers.search("10..100") == "No local matches."
    for query in ("../data", r"..\data", "TARGET_STUDY"):
        with pytest.raises(PermissionError):
            papers.search(query)
    prompt = papers.build_seed_report(SimpleNamespace(ask=lambda role, text: text))
    assert papers.catalog() in prompt and len(prompt) <= 12000
    assert prompt.count("[a.txt#") == 3 and "[a.txt#1:1]" in prompt
    assert "[a.txt#1:3]" in prompt and "[a.txt#1:4]" in prompt


def test_local_repair(workspace):
    llm = Mock()
    llm.ask.side_effect = ["print(missing)", "print(42)"]
    obs = analyze(workspace, load_config(CONFIG), llm, "compute x", 1, 2)
    assert obs.startswith("[Auto-repaired after 1 attempt(s)]") and "returncode=0" in obs
    role, prompt = llm.ask.call_args.args
    assert role == "execution"
    assert all(s in prompt for s in ("compute x", "sample.csv", "print(missing)", "NameError"))
    for suffix in ("", "_fix1"):
        assert (workspace / f"code/r01_q02{suffix}.py").exists()


@pytest.mark.parametrize("limit", [0, 2])
def test_repair_limit(workspace, limit):
    llm = Mock()
    llm.ask.side_effect = [f"raise ValueError({n})" for n in range(limit + 1)]
    cfg = replace(load_config(CONFIG), max_exec_repairs=limit)
    obs = analyze(workspace, cfg, llm, "compute x", 1, 1)
    assert obs.startswith(f"[Execution failed after {limit + 1} attempts]")
    assert "Traceback" in obs and f"ValueError: {limit}" in obs


def test_no_repair_on_timeout_or_denial(workspace):
    cfg = replace(load_config(CONFIG), execution_timeout_sec=1)
    llm = Mock()
    llm.ask.side_effect = ["import time\ntime.sleep(5)", "open('target_study')",
                           "p = 'data/sample.csv'\nopen(p, 'w')"]
    assert "TimeoutExpired" in analyze(workspace, cfg, llm, "test", 1, 1)
    for q in (2, 3):
        with pytest.raises(PermissionError):
            analyze(workspace, cfg, llm, "test", 1, q)
    assert llm.ask.call_count == 3


def test_page_ranges_and_blank_pages(workspace):
    paper = workspace / "related_work/paper.pdf"
    writer = PdfWriter()
    writer.append(paper)
    writer.add_blank_page(width=300, height=200)
    writer.append(paper)
    writer.write(paper)
    lit = Literature(workspace)
    assert lit.pages["paper.pdf"][1] == ""
    assert "[paper.pdf#1] Arithmetic mean" in lit.search("paper.pdf#1-2")
    assert "[paper.pdf#2]" in lit.search("paper.pdf#1-2")
    assert "paper.pdf#3" not in lit.search("paper.pdf#1-2")
    assert "Arithmetic mean" in lit.search("paper.pdf#3")
    assert "[paper.pdf#3:1]" in lit.search("paper.pdf#3:1")
    excerpt = lit.read_pages("paper.pdf", 1, 3, max_chars=60)
    assert "[TRUNCATED:" in excerpt and len(excerpt) <= 60
    with pytest.raises(PermissionError):
        lit.read_pages("../private.pdf", 1, 2)


def test_structured_memory():
    llm = Mock()
    llm.ask.return_value = "Small sample."
    report = """## Findings
Slope = -2.4
## Supporting artifacts
table.csv, row 7
## Limitations and null results
No difference, p = 0.87
## Superseded results
Old estimate 999
## Failed or unresolved attempts
Traceback line 654
"""
    memory = update_memory("Null effect = 0\n- Old estimate 999", report, llm)
    for line in ("Slope = -2.4", "table.csv, row 7", "No difference, p = 0.87", "Null effect = 0"):
        assert line in memory
    assert "999" not in memory and "654" not in memory and "Traceback" not in memory
    assert "999" not in llm.ask.call_args.args[1]
    numbered = "## 1. Findings\nGain = 1.2\n## 4. Superseded results\nOld estimate 999\n## 5. Failed or unresolved attempts\nError 777\n"
    mem2 = update_memory("- Old estimate 999", numbered, llm)
    assert "Gain = 1.2" in mem2 and "999" not in mem2 and "777" not in mem2


def test_repair_usage_and_config():
    cfg = load_config(CONFIG)
    assert cfg.enable_workspace_context and cfg.repair_mode == "rewrite"
    with pytest.raises(ValueError, match="repair_mode"):
        replace(cfg, repair_mode="invalid")
    cfg = replace(cfg, execution_model="worker", model_prices={"worker": {"prompt": 2, "completion": 3}})
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
        usage=SimpleNamespace(prompt_tokens=7, completion_tokens=2))
    llm = LLM(cfg, client)
    llm.ask("execution", "first")
    llm.ask("execution_repair", "patch")
    llm.ask("execution", "rewrite", repair=True)
    assert llm.usage["execution"]["cost_usd"] == pytest.approx(20 / 1e6)
    assert llm.usage["execution_repair"]["cost_usd"] == pytest.approx(40 / 1e6)
    assert all(call.kwargs["model"] == "worker" for call in client.chat.completions.create.call_args_list)


def test_resume_evidence_and_metrics(workspace):
    cfg = replace(load_config(CONFIG), max_rounds=1, enable_exploratory_round=False, repair_mode="patch")

    class RepairStub(Stub):
        def create(self, messages, **kwargs):
            role = messages[0]["content"].split()[-1]
            if role == "execution_repair":
                rejected = ("execution_repair" not in dict(self.calls))
                self.calls.append((role, messages[1]["content"]))
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                    content="invalid" if rejected else
                    "<<<<<<< SEARCH\nprint(missing)\n=======\nprint(42)\n>>>>>>> REPLACE"))],
                    usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5))
            response = super().create(messages, **kwargs)
            if role == "execution":
                response.choices[0].message.content += (
                    "\nopen('outputs/means.csv', 'w').write('mean\\n3.5\\n')\nprint(missing)")
            return response

    partial = Stub(["<literature>paper.pdf#1</literature>"])
    with pytest.raises(StopIteration):
        run(workspace, cfg, LLM(cfg, partial))
    stub = RepairStub(["<execution>Estimate mean</execution>", "<<STOP>>"])
    run(workspace, cfg, LLM(cfg, stub), resume=True)
    prompts = dict(stub.calls)
    assert "sample.csv" in prompts["director"] and "Installed packages" in prompts["execution"]
    assert "[paper.pdf#1] Arithmetic mean" in prompts["execution"]
    assert "## Failed or unresolved attempts" in prompts["round_report"]
    assert all(s in prompts["report"] for s in (
        "Background [paper.pdf#1:1]", "[paper.pdf#1] Arithmetic mean", "means.csv", "r01_q02_fix2.py"))
    path = workspace / "da_auto_trace/run_summary.json"
    metrics = json.loads(path.read_text())["metrics"]
    assert metrics["execution_attempts"] == 2 and metrics["execution_first_pass_rate"] == 0
    assert metrics["repair_success_rate"] == 0.5 and metrics["failed_attempts_with_outputs"] == 1
    assert metrics["literature_queries"] == 1 and metrics["report_evidence_chars"] > 0
    resumed = Stub([])
    run(workspace, cfg, LLM(cfg, resumed), resume=True)
    assert resumed.calls == [("report", prompts["report"])]
    metrics["report_evidence_chars"] *= 2
    assert json.loads(path.read_text())["metrics"] == metrics
