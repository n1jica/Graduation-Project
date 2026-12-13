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
            client = OpenAI(api_key=key, base_url=cfg.api_base, max_retries=0)
        self.client = client
        self.usage = defaultdict(lambda: dict(prompt_tokens=0, completion_tokens=0, cost_usd=0.0))

    def ask(self, role: str, prompt: str, stop: list[str] | None = None) -> str:
        cfg = self.cfg
        model = {"execution": cfg.execution_model, "memory": cfg.memory_model,
                 "compaction": cfg.memory_model}.get(role, cfg.director_model)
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
        record["prompt_tokens"] += tokens.prompt_tokens
        record["completion_tokens"] += tokens.completion_tokens
        record["cost_usd"] += (tokens.prompt_tokens * cfg.prompt_usd_per_million
                               + tokens.completion_tokens * cfg.completion_usd_per_million) / 1e6
        answer = response.choices[0].message.content
        if not answer or not answer.strip():
            raise ValueError(f"Empty response from {role}")
        return answer.strip()
