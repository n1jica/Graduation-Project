import os
from dataclasses import dataclass, fields
from pathlib import Path

import yaml
from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    api_base: str
    director_model: str
    execution_model: str
    memory_model: str
    prompt_usd_per_million: float
    completion_usd_per_million: float
    temperature: float
    seed: int
    max_rounds: int
    max_queries_per_round: int
    compact_after_chars: int
    execution_timeout_sec: int
    enable_exploratory_round: bool
    enable_text_reviewer: bool
    review_every_n_queries: int
    allow_online_literature: bool

    def __post_init__(self):
        if self.allow_online_literature:
            raise NotImplementedError("Online literature is reserved for TASK-02")
        for name in ("max_rounds", "max_queries_per_round", "compact_after_chars",
                     "execution_timeout_sec", "review_every_n_queries"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if not 0 <= self.temperature <= 2 or min(
            self.prompt_usd_per_million, self.completion_usd_per_million
        ) < 0:
            raise ValueError("Invalid temperature or token price")


def load_config(path: Path) -> Config:
    load_dotenv(Path.cwd() / ".env")
    values = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("Expected a YAML mapping")
    for name in ("api_base", "director_model", "execution_model", "memory_model"):
        values[name] = os.getenv("AGENT_" + name.upper(), values.get(name))
    for field in fields(Config):
        value = values.get(field.name)
        if field.type is float and type(value) is int:
            values[field.name] = float(value)
        elif type(value) is not field.type or (isinstance(value, str) and not value.strip()):
            raise ValueError(f"Missing or invalid {field.name}")
    return Config(**values)


def checked_path(root: Path, relative: str | Path) -> Path:
    path = root / relative
    if ("target_study" in str(path).casefold() or ".." in path.parts
            or path.resolve() != path or not path.is_relative_to(root)
            or (path.is_file() and path.stat().st_nlink > 1)):
        raise PermissionError(f"Forbidden workspace path: {path}")
    return path


def input_files(root: Path, folder: str) -> list[Path]:
    directory = checked_path(root, folder)
    if not directory.is_dir():
        raise NotADirectoryError(directory)
    return sorted(checked_path(root, path) for path in directory.rglob("*") if path.is_file())
