"""Cache TTL constants (seconds)."""


class TTL:
    RECOMMENDATION = 3600        # 1 hour — top-N lists are stable
    PRODUCT_RATING = 1800        # 30 min — ratings recomputed occasionally
    INGREDIENT_SAFETY = 86400    # 24 hours — ingredient data rarely changes
    LLM_EXPLANATION = 7200       # 2 hours — LLM responses are expensive
    JOB_STATUS = 300             # 5 min — image-analysis job status polling
