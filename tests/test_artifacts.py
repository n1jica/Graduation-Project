from dataclasses import replace
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from da_auto.artifacts import build_report_evidence, load_attempts, trusted_artifacts
from da_auto.config import load_config
from da_auto.loop import final_report
from da_auto.tools.executor import execute_with_status
from da_auto.tools.workspace import workspace_digest


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "related_work").mkdir()
    return load_config(Path("configs/da_auto_task03_pro.yaml"))


def script(name, value):
    png = BytesIO()
    Image.new("RGB", (12, 7), (value, 0, 0)).save(png, format="PNG")
    return f"""from pathlib import Path
Path('outputs/{name}.csv').write_text('value,unit\\n{value},m\\n')
Path('report/images/{name}.png').write_bytes({png.getvalue()!r})
print('FIGURE: images/{name}.png | Sample distance')
"""


def test_last_writer_and_report_filter(tmp_path, cfg):
    execute_with_status(tmp_path, cfg, script("lost", 3), 0, 1)
    execute_with_status(tmp_path, cfg, script("kept", 4), 1, 1, request="estimate length")
    bad = script("lost", 5) + script("failed", 6) + "raise ValueError('bad')"
    execute_with_status(tmp_path, cfg, bad, 1, 2)
    attempts = load_attempts(tmp_path)
    assert [a["round"] for a in attempts] == [0, 1, 1]
    assert [a["returncode"] for a in attempts] == [0, 0, 1]
    for a in attempts:
        path = tmp_path / f"da_auto_trace/round_{a['round']:02d}/attempts/{a['attempt_id']}.json"
        assert path.is_file()
    tables, images = trusted_artifacts(tmp_path, attempts)
    assert list(tables) == ["outputs/kept.csv"] and list(images) == ["report/images/kept.png"]
    assert (tmp_path / "outputs/lost.csv").read_text() == "value,unit\n5,m\n"
    assert (tmp_path / "report/images/failed.png").is_file()
    digest = workspace_digest(tmp_path, attempts=attempts)
    assert "kept.csv" in digest and "lost" not in digest and "failed" not in digest
    evidence = build_report_evidence(tmp_path, attempts, retrieved_lit=["[note.txt#1] sample"])
    for term in ("kept.csv", "4,m", "12x7", "r01_q01.py", "estimate length", "Sample distance",
                 "[note.txt#1] sample"):
        assert term in evidence
    assert "lost" not in evidence and "failed" not in evidence
    llm = Mock()
    llm.ask.return_value = "## Method\n## Results\n![plot](images/lost.png)\n## Discussion"
    with pytest.raises(ValueError, match="existing PNG"):
        final_report(tmp_path, llm, "task", "memory", trusted_images=images)
    llm.ask.assert_called_once()
    with pytest.raises(ValueError, match="existing PNG"):
        final_report(tmp_path, llm, "task", "memory")
    assert "images/lost.png" not in llm.ask.call_args.args[1]
    (tmp_path / "outputs/kept.csv").unlink()
    assert trusted_artifacts(tmp_path, attempts)[0] == {}


def test_timeout_and_interrupted_query_replay(tmp_path, cfg):
    execute_with_status(tmp_path, cfg, script("first", 1), 1, 1)
    rc, _ = execute_with_status(tmp_path, replace(cfg, execution_timeout_sec=1),
                                script("first", 2) + "import time\ntime.sleep(5)", 1, 1)
    attempts = load_attempts(tmp_path)
    assert rc is None and attempts[-1]["returncode"] is None
    assert len(attempts) == 2 and attempts[0]["script"] != attempts[1]["script"]
    assert trusted_artifacts(tmp_path, attempts) == ({}, {})


def test_large_table_and_internal_files(tmp_path, cfg):
    source = """from pathlib import Path
Path('outputs/rows.csv').write_text('a,b\\n' + '1,2\\n' * 30)
Path('outputs/_procedural_notes.csv').write_text('private')
Path('outputs/.mpl').mkdir(exist_ok=True)
Path('outputs/.mpl/log.csv').write_text('private')
"""
    execute_with_status(tmp_path, cfg, source, 1, 1)
    attempts = load_attempts(tmp_path)
    evidence = build_report_evidence(tmp_path, attempts)
    assert "30 rows x 2 columns" in evidence and "preview" in evidence and "a,b" in evidence
    assert evidence.count("1,2") == 5 and "private" not in evidence
    limited = build_report_evidence(tmp_path, attempts, retrieved_lit=["[doc#2] " + "a" * 500], max_chars=140)
    assert len(limited) <= 140 and "TRUNCATED" in limited and "[doc#2]" in limited
    excerpts = ["[doc#1] " + "a" * 500, "[doc#2] " + "b" * 500]
    shared = build_report_evidence(tmp_path, attempts, retrieved_lit=excerpts, max_chars=250)
    assert len(shared) <= 250 and all(s in shared for s in ("rows.csv", "[doc#1]", "[doc#2]"))
