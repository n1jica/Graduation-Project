from importlib import metadata
from pathlib import Path

import pytest
from openpyxl import Workbook

from da_auto.tools.workspace import inspect_table, installed_packages, workspace_digest


def test_raw_workbook_and_mixed_samples(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    book = Workbook()
    sheet = book.active
    sheet.title = "Run A"
    sheet.append(["rate\n(m/s)", "empty", "rate\n(m/s)"])
    for value in [1, 2, 3, 4, 5, 6, "/", "N.D."]:
        sheet.append([value, None, 1])
    book.create_sheet("Run B").append(["value"])
    path = data / "observations.xlsx"
    book.save(path)
    first, second = inspect_table(path)
    assert (first["sheet"], second["sheet"]) == ("Run A", "Run B")
    assert first["header_assumption"] == 0 and first["raw_preview"][1] == (1, None, 1)
    value, empty, duplicate = first["columns"]
    assert value["name"] == duplicate["name"] == repr("rate\n(m/s)")
    assert value["non_null"] == 8 and empty["non_null"] == 0
    assert {"1", "'/'", "'N.D.'"} <= set(value["samples"])
    digest = workspace_digest(tmp_path)
    assert all(word in digest for word in ("Run B", "Run A", "0/8", "raw_preview", "'N.D.'"))


def test_sample_and_shared_schema(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    for i in (1, 2):
        (data / f"batch{i}.csv").write_text("score,group\n" + "1,A\n" * i)
    (data / "wide.tsv").write_text("time\tmass\n" + "1\t4\n" * 2001)
    (data / "info.bin").write_bytes(b"123")
    text = workspace_digest(tmp_path)
    assert "profile=sampled; sampled_rows=2000" in text and "2000/2000" in text
    assert "batch1.csv rows=1" in text and "batch2.csv rows=2" in text
    assert "Shared schema" in text and "info.bin (.bin, 3 bytes)" in text
    brief = workspace_digest(tmp_path, compact=True)
    assert brief.count("'score'") == 1 and "raw_preview" not in brief
    for request in ("wide.tsv", "mass"):
        text = workspace_digest(tmp_path, request, max_chars=160)
        assert "wide.tsv" in text and "OMITTED" in text and len(text) <= 160


def test_allowed_inputs_only(tmp_path, monkeypatch):
    for folder in ("target_study", "data", "outputs", "outputs/.mpl", "data/target_study"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "secret.csv").write_bytes(b"\xff")
    (tmp_path / "data/secret.csv").write_text("normal\n2\n")
    (tmp_path / "outputs/secret.csv").write_text("legacy\n3\n")
    (tmp_path / "outputs/_procedural_log.csv").write_bytes(b"\xff")
    original = Path.iterdir

    def guarded(path):
        assert path != tmp_path and path.name not in {"target_study", ".mpl"}
        return original(path)

    monkeypatch.setattr(Path, "iterdir", guarded)
    digest = workspace_digest(tmp_path)
    assert "provenance unknown" in digest and "legacy" in digest
    assert "legacy" not in workspace_digest(tmp_path, attempts=[{"changed": [], "returncode": 0}])
    with pytest.raises(PermissionError):
        inspect_table(tmp_path / "target_study/secret.csv")


def test_installed_versions():
    packages = installed_packages()
    assert packages["pandas"] == metadata.version("pandas")
    assert all(isinstance(k, str) and isinstance(v, str) and v for k, v in packages.items())
