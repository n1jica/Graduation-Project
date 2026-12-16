from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from da_auto.artifacts import load_attempts
from da_auto.config import load_config
from da_auto.loop import analyze
from da_auto.tools.patch import apply_patch


def block(old, new):
    return f"<<<<<<< SEARCH\n{old}\n=======\n{new}\n>>>>>>> REPLACE"


def test_exact_blocks():
    source = "if True:\n    a = 1\n    b = 2\n"
    first = block("    a = 1", "    x = 4")
    assert apply_patch(source, first) == "if True:\n    x = 4\n    b = 2\n"
    patches = [first, block("x = 4", "x = 5"), block("b = 2", "b = x")]
    assert apply_patch(source, "\n".join(patches)) == "if True:\n    x = 5\n    b = x\n"
    assert apply_patch(source, "```diff\n" + first + "\n```") == "if True:\n    x = 4\n    b = 2\n"


@pytest.mark.parametrize("reply", [
    block("missing", "x"), block("a", "b"), block("aa", "b"), block(" ", "x"),
    "\n".join([block("aaa", "aaa")] * 4), "aaa", block("aaa", "b")[:-1],
    block("aaa", "b") + "\n<<<<<<< SEARCH", "text\n" + block("aaa", "b"),
])
def test_invalid_blocks(reply):
    with pytest.raises(ValueError):
        apply_patch("aaa", reply)


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data/item.csv").write_text("count\n5\n")
    (tmp_path / "related_work").mkdir()
    return load_config(Path("configs/da_auto_task03_pro.yaml"))


def test_rejection_uses_budget_and_feedback(tmp_path, cfg):
    llm = Mock()
    llm.ask.side_effect = ["print(missing)", "print(42)"]
    obs = analyze(tmp_path, cfg, llm, "inspect", 1, 1)
    assert "Patch rejected" in obs and "NameError" in obs and llm.ask.call_count == 2
    role, prompt = llm.ask.call_args.args
    assert role == "execution_repair" and "_install_guard" not in prompt
    assert all(s in prompt for s in ("inspect", "count", "NameError", "print(missing)", "<<<<<<< SEARCH"))
    llm.ask.side_effect = ["print(missing)", block("other", "42"), block("missing", "42")]
    obs = analyze(tmp_path, replace(cfg, max_exec_repairs=2), llm, "inspect", 1, 2)
    assert "SEARCH not found" in llm.ask.call_args.args[1]
    assert "returncode=0" in obs and "42" in obs
    assert [a["returncode"] for a in load_attempts(tmp_path)] == [1, 1, 0]


@pytest.mark.parametrize("replacement", [
    "open('data/item.csv', 'w')", "name = 'data/item.csv'\nopen(name, 'w')",
])
def test_patched_script_still_sandboxed(tmp_path, cfg, replacement):
    llm = Mock()
    llm.ask.side_effect = ["print(missing)", block("print(missing)", replacement)]
    with pytest.raises(PermissionError):
        analyze(tmp_path, replace(cfg, max_exec_repairs=2), llm, "inspect", 1, 1)
    assert llm.ask.call_count == 2
    assert "PermissionError" in load_attempts(tmp_path)[-1]["error"]
    assert (tmp_path / "data/item.csv").read_text() == "count\n5\n"
