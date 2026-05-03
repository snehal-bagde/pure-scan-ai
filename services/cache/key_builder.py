"""Static key builder. Always cache top-10 and slice on read."""


class CacheKeyBuilder:
    @staticmethod
    def recommendation(category: str, _limit: int = 10) -> str:
        """Always key on top10 regardless of requested limit; caller slices."""
        return f"recommendation:{category}:top10"

    @staticmethod
    def product_rating(product_id: str) -> str:
        return f"product_rating:{product_id}"

    @staticmethod
    def ingredient_safety(ingredient_id: str, category: str) -> str:
        return f"ingredient_safety:{ingredient_id}:{category}"

    @staticmethod
    def llm_explanation(product_id: str, category: str) -> str:
        return f"llm_explanation:{product_id}:{category}"

    @staticmethod
    def job_status(job_id: str) -> str:
        return f"job:{job_id}:status"
