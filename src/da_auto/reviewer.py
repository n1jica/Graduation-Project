def review(cfg, llm, query_no, report):
    if cfg.enable_text_reviewer and query_no % cfg.review_every_n_queries == 0:
        return llm.ask("reviewer", "Review this in-progress report for methodological flaws "
                       "and unsupported claims. Give concise advice.\n" + report)
    return None
