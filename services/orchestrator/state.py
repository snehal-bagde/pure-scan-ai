from typing import Optional, List, TypedDict


class GraphState(TypedDict):
    # Input
    query: str
    intent: str                     # recommendation | analysis | explanation | comparison
    category: str                   # food | cosmetic_leave_on | cosmetic_wash_off
    needs_explanation: bool

    # Populated by fetch_node
    product_ids: List[str]
    ingredient_list: List[str]      # canonical ingredient names

    # Populated by rating_node
    ratings: dict                   # {product_id: RatingResult}

    # Populated by retrieval_node
    retrieved_context: str          # concatenated text for LLM context

    # Populated by llm_node
    llm_response: str

    # Metadata
    error: Optional[str]
    cache_hit: bool
    metadata: dict
