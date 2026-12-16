import math
import os
from dataclasses import dataclass, field, fields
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
    max_exec_repairs: int = 2
    model_prices: dict[str, dict[str, float]] = field(default_factory=dict)
    enable_workspace_context: bool = True
    repair_mode: str = "rewrite"

    def __post_init__(self):
        if type(self.enable_workspace_context) is not bool:
            raise ValueError("enable_workspace_context must be a boolean")
        if self.repair_mode not in ("rewrite", "patch"):
            raise ValueError("repair_mode must be rewrite or patch")
        if self.allow_online_literature:
            raise NotImplementedError("Online literature is not implemented")
        if type(self.max_exec_repairs) is not int or self.max_exec_repairs < 0:
            raise ValueError("max_exec_repairs must be a nonnegative integer")
        if not isinstance(self.model_prices, dict):
            raise ValueError("model_prices must be a mapping")
        prices = {}
        for model, rates in self.model_prices.items():
            if not isinstance(model, str) or not model.strip() or not isinstance(rates, dict):
                raise ValueError(f"Invalid model_prices entry: {model!r}")
            prices[model] = {}
            for key in ("prompt", "completion"):
                rate = rates.get(key)
                if type(rate) not in (int, float) or not 0 <= rate < math.inf:
                    raise ValueError(f"Invalid model_prices.{model}.{key}")
                prices[model][key] = float(rate)
        object.__setattr__(self, "model_prices", prices)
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
        if values.get(name) in (None, ""):
            values[name] = os.getenv("AGENT_" + name.upper())
    for field in fields(Config):
        if field.name in ("max_exec_repairs", "model_prices", "enable_workspace_context", "repair_mode"):
            continue  # Validated by Config, including when constructed directly.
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
