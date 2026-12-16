import os
from collections import defaultdict

from openai import OpenAI

from .config import Config


class LLM:
    def __init__(self, cfg: Config, client=None):
        self.cfg = cfg
        if client is None:
            key = os.getenv("AGENT_API_KEY")
            if not key:
                raise ValueError("Missing AGENT_API_KEY")
            client = OpenAI(api_key=key, base_url=cfg.api_base, max_retries=2)
        self.client = client
        self.usage = defaultdict(lambda: dict(prompt_tokens=0, completion_tokens=0, cost_usd=0.0))

    def ask(self, role: str, prompt: str, stop: list[str] | None = None, *,
            repair: bool = False) -> str:
        cfg = self.cfg
        model = cfg.director_model
        if repair:
            role = "execution_repair"
        if role in {"execution", "execution_repair"}:
            model = cfg.execution_model
        elif role in {"memory", "compaction", "literature"}:
            model = cfg.memory_model
        kwargs = dict(
            model=model, temperature=cfg.temperature, seed=cfg.seed,
            messages=[{"role": "system", "content": f"DA-Auto role: {role}"},
                      {"role": "user", "content": prompt}],
        )
        if stop:
            kwargs["stop"] = stop
        response = self.client.chat.completions.create(**kwargs)
        tokens = response.usage
        record = self.usage[role]
        record["model"] = model
        record["calls"] = record.get("calls", 0) + 1
        record["prompt_tokens"] += tokens.prompt_tokens
        record["completion_tokens"] += tokens.completion_tokens
        rates = cfg.model_prices.get(model, {})
        record["cost_usd"] += (
            tokens.prompt_tokens * rates.get("prompt", cfg.prompt_usd_per_million)
            + tokens.completion_tokens * rates.get("completion", cfg.completion_usd_per_million)
        ) / 1e6
        answer = response.choices[0].message.content
        if not answer or not answer.strip():
            raise ValueError(f"Empty response from {role}")
        return answer.strip()
