# Skill: LangGraph Orchestrator

## Role
You are implementing the **LangGraph workflow orchestrator** for PureScan AI. The orchestrator is only invoked when the Decision Engine determines that AI-level reasoning is needed. Nodes must be lightweight — all heavy logic lives in service classes.

---

## Critical Rules

- The orchestrator is **never** the first call — Decision Engine gates it
- LLM node is **conditional** — only runs when explanation is requested
- Every node must log its entry/exit with structlog
- State is immutable between nodes — return updated copy
- Nodes call services — they do NOT contain business logic
- Graph must handle errors gracefully — failed nodes set `state["error"]`

---

## State Definition (services/orchestrator/state.py)

```python
from typing import TypedDict, Optional, List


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
```

---

## Graph Definition (services/orchestrator/graph.py)

```python
from langgraph.graph import StateGraph, END
from services.orchestrator.state import GraphState
from services.orchestrator.nodes.intent_node import intent_node
from services.orchestrator.nodes.fetch_node import fetch_node
from services.orchestrator.nodes.rating_node import rating_node
from services.orchestrator.nodes.retrieval_node import retrieval_node
from services.orchestrator.nodes.llm_node import llm_node


def needs_explanation(state: GraphState) -> str:
    if state.get("error"):
        return "end"
    return "retrieval" if state.get("needs_explanation") else "end"


def build_graph() -> StateGraph:
    graph = StateGraph(GraphState)

    graph.add_node("intent", intent_node)
    graph.add_node("fetch", fetch_node)
    graph.add_node("rating", rating_node)
    graph.add_node("retrieval", retrieval_node)
    graph.add_node("llm", llm_node)

    graph.set_entry_point("intent")
    graph.add_edge("intent", "fetch")
    graph.add_edge("fetch", "rating")
    graph.add_conditional_edges(
        "rating",
        needs_explanation,
        {
            "retrieval": "retrieval",
            "end": END,
        },
    )
    graph.add_edge("retrieval", "llm")
    graph.add_edge("llm", END)

    return graph.compile()


orchestrator_graph = build_graph()
```

---

## Node: Intent Detection (services/orchestrator/nodes/intent_node.py)

```python
import structlog
from services.orchestrator.state import GraphState
from core.constants import QueryIntent

logger = structlog.get_logger()

EXPLANATION_KEYWORDS = {"why", "explain", "how", "what", "reason", "cause", "effect", "compare"}


def intent_node(state: GraphState) -> GraphState:
    logger.info("intent_node.enter", query=state["query"])

    query_lower = state["query"].lower()
    needs_explanation = any(kw in query_lower for kw in EXPLANATION_KEYWORDS)

    # Determine intent from query structure
    if "recommend" in query_lower or "best" in query_lower or "top" in query_lower:
        intent = QueryIntent.RECOMMENDATION.value
    elif "compare" in query_lower or "vs" in query_lower:
        intent = QueryIntent.COMPARISON.value
        needs_explanation = True
    elif needs_explanation:
        intent = QueryIntent.EXPLANATION.value
    else:
        intent = QueryIntent.ANALYSIS.value

    logger.info("intent_node.exit", intent=intent, needs_explanation=needs_explanation)
    return {**state, "intent": intent, "needs_explanation": needs_explanation}
```

---

## Node: Product/Ingredient Fetch (services/orchestrator/nodes/fetch_node.py)

```python
import structlog
from services.orchestrator.state import GraphState

logger = structlog.get_logger()


async def fetch_node(state: GraphState) -> GraphState:
    logger.info("fetch_node.enter", intent=state["intent"])

    if state.get("error"):
        return state

    try:
        from data.repositories.product_repo import ProductRepository
        from data.repositories.ingredient_repo import IngredientRepository
        # Repositories are injected via state metadata or context
        # In production, pass session via state["metadata"]["session"]

        session = state["metadata"].get("session")
        product_repo = ProductRepository(session)

        if state["intent"] == "recommendation":
            products = await product_repo.get_top_by_category(
                category=state["category"],
                limit=state["metadata"].get("limit", 10),
            )
            product_ids = [str(p.id) for p in products]
        else:
            product_ids = state.get("product_ids", [])

        logger.info("fetch_node.exit", product_count=len(product_ids))
        return {**state, "product_ids": product_ids}

    except Exception as e:
        logger.error("fetch_node.error", error=str(e))
        return {**state, "error": f"fetch_failed: {e}"}
```

---

## Node: Rating (services/orchestrator/nodes/rating_node.py)

```python
import structlog
from services.orchestrator.state import GraphState
from services.rating_engine.engine import RatingEngine
from services.rating_engine.rules import RulesLoader
from core.constants import Category

logger = structlog.get_logger()

_engine = RatingEngine()  # stateless singleton


async def rating_node(state: GraphState) -> GraphState:
    logger.info("rating_node.enter", product_count=len(state.get("product_ids", [])))

    if state.get("error") or not state.get("product_ids"):
        return state

    session = state["metadata"].get("session")
    loader = RulesLoader(session)
    category = Category(state["category"])

    ratings = {}
    for pid in state["product_ids"]:
        rules, concentrations = await loader.load_rules_for_product(pid, category)
        result = _engine.calculate(
            product_id=pid,
            category=category,
            ingredient_rules=rules,
            ingredient_concentrations=concentrations,
        )
        ratings[pid] = result

    logger.info("rating_node.exit", rated=len(ratings))
    return {**state, "ratings": ratings}
```

---

## Node: Retrieval (services/orchestrator/nodes/retrieval_node.py)

```python
import structlog
from services.orchestrator.state import GraphState
from services.search.hybrid_rag import HybridRAG

logger = structlog.get_logger()


async def retrieval_node(state: GraphState) -> GraphState:
    logger.info("retrieval_node.enter")

    if state.get("error"):
        return state

    try:
        rag = HybridRAG()
        context_chunks = await rag.retrieve(
            query=state["query"],
            category=state["category"],
            top_k=5,
        )
        retrieved_context = "\n\n".join(context_chunks)
        logger.info("retrieval_node.exit", chunks=len(context_chunks))
        return {**state, "retrieved_context": retrieved_context}

    except Exception as e:
        logger.error("retrieval_node.error", error=str(e))
        return {**state, "error": f"retrieval_failed: {e}", "retrieved_context": ""}
```

---

## Node: LLM Explanation (services/orchestrator/nodes/llm_node.py)

```python
import structlog
from services.orchestrator.state import GraphState
from services.llm.model_router import ModelRouter
from services.llm.prompt_templates import build_explanation_prompt

logger = structlog.get_logger()

_router = ModelRouter()


async def llm_node(state: GraphState) -> GraphState:
    logger.info("llm_node.enter")

    if state.get("error"):
        return {**state, "llm_response": ""}

    prompt = build_explanation_prompt(
        query=state["query"],
        context=state.get("retrieved_context", ""),
        ratings=state.get("ratings", {}),
        category=state["category"],
    )

    try:
        response = await _router.generate(
            prompt=prompt,
            complexity=state["metadata"].get("complexity", "medium"),
        )
        logger.info("llm_node.exit", response_len=len(response))
        return {**state, "llm_response": response}

    except Exception as e:
        logger.error("llm_node.error", error=str(e))
        return {**state, "llm_response": "Analysis unavailable — please try again.", "error": None}
```

---

## Orchestrator Entrypoint (services/orchestrator/__init__.py)

```python
from services.orchestrator.graph import orchestrator_graph
from services.orchestrator.state import GraphState
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

logger = structlog.get_logger()


async def run_orchestrator(
    query: str,
    category: str,
    session: AsyncSession,
    product_ids: list[str] | None = None,
    ingredient_list: list[str] | None = None,
    limit: int = 5,
) -> GraphState:
    initial_state: GraphState = {
        "query": query,
        "intent": "",
        "category": category,
        "needs_explanation": False,
        "product_ids": product_ids or [],
        "ingredient_list": ingredient_list or [],
        "ratings": {},
        "retrieved_context": "",
        "llm_response": "",
        "error": None,
        "cache_hit": False,
        "metadata": {"session": session, "limit": limit},
    }

    logger.info("orchestrator.start", query=query, category=category)
    result = await orchestrator_graph.ainvoke(initial_state)
    logger.info("orchestrator.end", error=result.get("error"))
    return result
```

---

## Flow Summary

```
intent_node → fetch_node → rating_node
                                │
                   needs_explanation?
                   YES           NO
                    ↓             ↓
             retrieval_node      END
                    ↓
               llm_node
                    ↓
                   END
```

---

## What the Orchestrator Must NOT Do

- Must not call the DB directly — use repositories
- Must not compute ratings inline — use RatingEngine
- Must not format final API responses — controllers do that
- Must not be called for simple cache-hit queries — Decision Engine handles that
- Must not have LLM as a required dependency — always gracefully degrade
