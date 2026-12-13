import argparse
from pathlib import Path

from .config import checked_path, input_files, load_config
from .llm import LLM
from .loop import run


def main():
    parser = argparse.ArgumentParser(description="Run DA-Auto on a ResearchClawBench workspace")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path("configs/da_auto_default.yaml"))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    cfg = load_config(args.config)
    root = args.workspace.resolve(strict=True)
    instructions = checked_path(root, "INSTRUCTIONS.md")
    if not instructions.is_file():
        raise FileNotFoundError(instructions)
    data = input_files(root, "data")
    papers = input_files(root, "related_work")
    if args.dry_run:
        print(f"Workspace: {root}")
        print(f"Data files: {len(data)} | PDFs: {sum(p.suffix.lower() == '.pdf' for p in papers)}")
        print(f"Models: director={cfg.director_model}, execution={cfg.execution_model}, "
              f"memory={cfg.memory_model}")
        print(f"Plan: exploratory={cfg.enable_exploratory_round}, rounds={cfg.max_rounds}, "
              f"queries/round={cfg.max_queries_per_round}, seed={cfg.seed}")
        print(f"Local literature only | text reviewer={cfg.enable_text_reviewer}")
        print("Dry run complete. No LLM requests.")
        return
    run(root, cfg, LLM(cfg), resume=args.resume)


if __name__ == "__main__":
    main()
