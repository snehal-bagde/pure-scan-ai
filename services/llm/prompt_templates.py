"""Prompt templates for LLM explanation, ingredient analysis, and comparison tasks."""
from typing import Optional


def build_explanation_prompt(
    query: str,
    context: str,
    ratings: dict,
    category: str,
) -> str:
    """Build the prompt for ingredient explanation requests."""
    ratings_section = ""
    if ratings:
        ratings_section = "\n\nProduct Safety Ratings:\n"
        for product_id, result in ratings.items():
            ratings_section += f"- Product {product_id}: {result.final_score}/10 (category: {category})\n"
            for ing in result.ingredient_results[:5]:
                if ing.adjusted_penalty > 0:
                    ratings_section += (
                        f"  • {ing.ingredient_name}: {ing.severity_level.value} "
                        f"(penalty: {ing.adjusted_penalty})\n"
                    )

    context_section = ""
    if context:
        context_section = f"\n\nRelevant Reference Information:\n{context[:2000]}"

    return f"""User Question: {query}

Product Category: {category}
{ratings_section}
{context_section}

Based on the above information, please answer the user's question clearly and factually.
Focus on explaining WHY specific ingredients are rated as they are, and what the safety implications are."""


def build_ingredient_explanation_prompt(
    ingredient_name: str,
    category: str,
    severity: str,
    context: str,
) -> str:
    return f"""Explain the safety of the ingredient "{ingredient_name}" for {category} products.

Safety rating: {severity}

Reference information:
{context[:1500]}

Provide a clear 2-3 sentence explanation of:
1. What this ingredient does
2. Why it has a {severity} safety rating for {category}
3. Any relevant consumer guidance"""


def build_comparison_prompt(
    product_a_name: str,
    product_a_score: float,
    product_a_concerns: list[str],
    product_b_name: str,
    product_b_score: float,
    product_b_concerns: list[str],
    category: str,
    context: str,
) -> str:
    return f"""Compare these two {category} products for safety:

Product A: {product_a_name}
  Safety Score: {product_a_score}/10
  Key Concerns: {", ".join(product_a_concerns) or "None"}

Product B: {product_b_name}
  Safety Score: {product_b_score}/10
  Key Concerns: {", ".join(product_b_concerns) or "None"}

Reference information:
{context[:1500]}

Provide a clear comparison explaining:
1. Which product is safer and why
2. The main differences in their ingredient profiles
3. Who should prefer each product"""

def build_ingredient_research_prompt(ingredient_name: str) -> str:
    """Prompt for researching unknown ingredients."""
    return f"""Analyze the ingredient "{ingredient_name}".
    Provide a JSON response with the following fields:
    - name: Canonical INCI name
    - description_simple: Clear, consumer-friendly benefit/use description (1-2 sentences)
    - inci_name: Official INCI name
    - typical_severity: One of: "safe", "mild", "moderate", "severe"
    - typical_penalty: 0.0 to 4.0
    - category_notes: Any category-specific safety notes
    
    Response MUST be valid JSON only."""
