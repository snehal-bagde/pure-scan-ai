# PureScan AI — Claude System Context

You are a senior AI backend architect working on **PureScan AI**, a production-grade, fully open-source ingredient analysis and recommendation platform. This document is your complete system reference. Read it before generating any code.

---

## 1. Project Vision

An AI-powered platform that:
- Accepts food/cosmetic product labels (text or image)
- Extracts and normalizes ingredient lists
- Rates each ingredient per safety category using deterministic rules
- Provides recommendations ranked by safety score
- Generates natural-language explanations ONLY via LLM (never core logic)
- Scales to millions of users with minimal infrastructure cost

**Core philosophy: Data > Model. Deterministic > LLM. Cache-first. Async-first.**

---

## 2. Technology Stack (100% Open Source — No Paid APIs Ever)

| Layer | Technology |
|---|---|
| API Framework | FastAPI |
| Workflow Orchestration | LangGraph |
| Relational DB | PostgreSQL (SQLAlchemy ORM) |
| Vector DB | Qdrant |
| Knowledge Graph | Neo4j Community Edition |
| Cache / Queue | Redis |
| Message Broker | Kafka (or Redpanda as drop-in) |
| Object Storage | MinIO |
| OCR | PaddleOCR |
| Vision LLM | LLaVA (via vLLM) |
| LLM Inference | vLLM |
| LLM Models | Gemma 2B (fast), Gemma 9B (medium), Mixtral 8x7B (complex) |
| Embeddings | BGE-M3 |
| Reranker | BGE-Reranker-v2-m3 |
| Monitoring | Prometheus + Grafana + OpenTelemetry |
| Container | Docker + Kubernetes |

---

## 3. High-Level Architecture

```
User Request
    │
    ▼
API Gateway (FastAPI)
    │
    ▼
Decision Engine ──────────────────────────────────────────────────────┐
    │                                                                   │
    ├── Cache Hit? ──► Redis ──► Return                                │
    │                                                                   │
    ├── Structured Query? ──► PostgreSQL ──► Rating Engine ──► Return  │
    │                                                                   │
    └── Needs AI? ──► LangGraph Orchestrator ──────────────────────────┘
                            │
                ┌───────────┼───────────┐
                ▼           ▼           ▼
           PostgreSQL    Neo4j       Qdrant
                            │
                            ▼
                       vLLM (explanation only)
                            │
                            ▼
                        Response

Image Upload Path:
  Upload ──► MinIO ──► Kafka ──► OCR Worker + Vision Worker ──► Normalize ──► Above pipeline
```

---

## 4. Monorepo Folder Structure

```
pure-scan-ai/
├── api/
│   ├── main.py                    # FastAPI app factory
│   ├── routes/
│   │   ├── recommendations.py
│   │   ├── analyze_text.py
│   │   └── analyze_image.py
│   ├── controllers/
│   │   ├── recommendation_controller.py
│   │   └── analysis_controller.py
│   ├── schemas/
│   │   ├── request_schemas.py
│   │   └── response_schemas.py
│   ├── middlewares/
│   │   ├── logging_middleware.py
│   │   └── rate_limit_middleware.py
│   └── dependencies.py
│
├── services/
│   ├── decision_engine/
│   │   └── engine.py
│   ├── orchestrator/
│   │   ├── graph.py               # LangGraph workflow
│   │   ├── nodes/
│   │   │   ├── intent_node.py
│   │   │   ├── fetch_node.py
│   │   │   ├── rating_node.py
│   │   │   ├── retrieval_node.py
│   │   │   └── llm_node.py
│   │   └── state.py
│   ├── rating_engine/
│   │   ├── engine.py
│   │   ├── rules.py
│   │   └── models.py
│   ├── search/
│   │   ├── hybrid_rag.py
│   │   ├── vector_search.py
│   │   └── graph_search.py
│   ├── vision/
│   │   ├── ocr_service.py
│   │   └── llava_service.py
│   ├── llm/
│   │   ├── vllm_client.py
│   │   ├── prompt_templates.py
│   │   └── model_router.py
│   └── cache/
│       ├── redis_client.py
│       ├── key_builder.py
│       └── query_normalizer.py
│
├── data/
│   ├── models/
│   │   ├── base.py
│   │   ├── ingredient.py
│   │   ├── product.py
│   │   └── product_ingredient.py
│   ├── repositories/
│   │   ├── ingredient_repo.py
│   │   └── product_repo.py
│   ├── vector/
│   │   └── qdrant_client.py
│   └── graph/
│       └── neo4j_client.py
│
├── workers/
│   ├── ocr_worker.py
│   ├── vision_worker.py
│   └── analytics_worker.py
│
├── infra/
│   ├── docker-compose.yml
│   ├── docker-compose.dev.yml
│   ├── k8s/
│   │   ├── api-deployment.yaml
│   │   ├── worker-deployment.yaml
│   │   ├── redis.yaml
│   │   ├── kafka.yaml
│   │   └── minio.yaml
│   └── monitoring/
│       ├── prometheus.yml
│       └── grafana-dashboard.json
│
├── scripts/
│   ├── seed_data.py
│   └── download_models.py
│
├── tests/
│   ├── unit/
│   └── integration/
│
├── .env.example
├── requirements.txt
└── README.md
```

---

## 5. Database Schema (PostgreSQL)

### Table: `ingredients`
```sql
CREATE TABLE ingredients (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        VARCHAR(255) NOT NULL UNIQUE,
    aliases     JSONB DEFAULT '[]',
    inci_name   VARCHAR(255),
    cas_number  VARCHAR(50),
    description_simple      TEXT,
    description_scientific  TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_ingredients_name ON ingredients(name);
CREATE INDEX idx_ingredients_aliases ON ingredients USING GIN(aliases);
```

### Table: `products`
```sql
CREATE TABLE products (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            VARCHAR(500) NOT NULL,
    brand           VARCHAR(255),
    category        VARCHAR(100) NOT NULL,  -- food | cosmetic_leave_on | cosmetic_wash_off
    barcode         VARCHAR(100) UNIQUE,
    rating_score    NUMERIC(4,2),
    rating_computed_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_products_category ON products(category);
CREATE INDEX idx_products_rating ON products(rating_score DESC);
```

### Table: `product_ingredients`
```sql
CREATE TABLE product_ingredients (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id      UUID REFERENCES products(id) ON DELETE CASCADE,
    ingredient_id   UUID REFERENCES ingredients(id),
    concentration   NUMERIC(5,4),       -- 0.0 to 1.0
    position        INTEGER NOT NULL,   -- order in ingredient list (1 = highest concentration)
    UNIQUE(product_id, ingredient_id)
);
```

### Table: `ingredient_category_scores`
```sql
CREATE TABLE ingredient_category_scores (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ingredient_id   UUID REFERENCES ingredients(id),
    category        VARCHAR(100) NOT NULL,  -- food | cosmetic_leave_on | cosmetic_wash_off
    severity_level  VARCHAR(20) NOT NULL CHECK (severity_level IN ('safe','mild','moderate','severe')),
    penalty_weight  NUMERIC(4,2) NOT NULL DEFAULT 0,  -- 0, 1, 2, 4
    safe_limit      NUMERIC(10,6),          -- concentration threshold (NULL = no limit)
    exposure_type   VARCHAR(20) NOT NULL CHECK (exposure_type IN ('wash_off','leave_on','ingestible')),
    notes           TEXT,
    UNIQUE(ingredient_id, category)
);
```

---

## 6. Decision Engine Logic (Critical — Must Be Respected)

The Decision Engine is the **first and most important layer** after the API. It prevents unnecessary DB hits and LLM calls.

```
Request
  │
  ├─► Is it a simple recommendation with normalized intent? → Check Redis → Serve from cache
  │
  ├─► Is it a structured query (product lookup, ingredient safety)? → Hit PostgreSQL → Rating Engine
  │
  ├─► Does it require reasoning or explanation? → Route to LangGraph Orchestrator
  │
  └─► Default → LangGraph Orchestrator
```

| Query Type | Route |
|---|---|
| "best sunscreen" / "top 5 sunscreen" | Cache → PostgreSQL |
| "is titanium dioxide safe?" | PostgreSQL → Rule lookup |
| "why is this ingredient bad for oily skin?" | LangGraph → LLM |
| "analyze this image" | Async Kafka pipeline → LangGraph |
| "compare these two products" | LangGraph → LLM |

---

## 7. Rating Engine Rules (Deterministic — Never Use LLM Here)

### Severity → Penalty Mapping
| Severity | Penalty |
|---|---|
| safe | 0 |
| mild | -1 |
| moderate | -2 |
| severe | -4 |

### Base Formula
```
score = 10
for each ingredient:
    rule = get_rule(ingredient, category)
    penalty = rule.penalty_weight
    if rule.exposure_type == "wash_off":
        penalty *= 0.5
    if rule.concentration is not None and rule.concentration < rule.safe_limit:
        penalty *= 0.25   # below safe threshold: negligible
    score -= penalty
```

### Severe Override Rule
```
severe_count = count(ingredients where severity == "severe")
if severe_count >= 1:
    score = min(score, 4)   # cap at 4 regardless of other ingredients
```

### Final Clamp
```
return max(1, round(score, 1))
```

### Category Awareness
- `food` category: full penalty always
- `cosmetic_leave_on`: full penalty
- `cosmetic_wash_off`: penalty × 0.5 (reduced skin exposure)

---

## 8. Cache Strategy (Intent-Based, Never Raw Text)

### Key Format
```
{intent}:{category}:{parameter}
```

### Examples
| User Query | Normalized Cache Key |
|---|---|
| "best sunscreen for oily skin" | `recommendation:sunscreen:top5` |
| "top sunscreen products" | `recommendation:sunscreen:top5` |
| "safe sunscreen list" | `recommendation:sunscreen:top10` |
| ingredient safety lookup | `ingredient:safety:{ingredient_id}` |
| product rating | `product:rating:{product_id}:{category}` |

### TTL Strategy
| Data Type | TTL |
|---|---|
| Recommendation lists | 3600s (1 hour) |
| Product ratings | 86400s (24 hours) |
| Ingredient safety | 604800s (7 days) |
| LLM explanations | 3600s (1 hour) |

### Optimization Pattern
Always cache top 10, serve slices:
```python
top10 = redis.get("recommendation:sunscreen:top10")
return top10[:n]  # serve top 3, 5, or 10 from same cache entry
```

---

## 9. LangGraph Orchestrator Flow

```
START
  │
  ▼
[intent_node] ──► classify query type and extract params
  │
  ▼
[fetch_node] ──► load product/ingredient data from PostgreSQL
  │
  ▼
[rating_node] ──► run Rating Engine (deterministic, no LLM)
  │
  ├── if explanation needed ──►
  │         [retrieval_node] ──► Hybrid RAG (Qdrant + Neo4j + PostgreSQL)
  │                │
  │                ▼
  │          [llm_node] ──► vLLM for natural language explanation
  │
  └── if no explanation needed ──► direct to END
  │
  ▼
END
```

### State Schema
```python
class GraphState(TypedDict):
    query: str
    intent: str             # recommendation | analysis | explanation | comparison
    category: str           # food | cosmetic_leave_on | cosmetic_wash_off
    product_ids: list[str]
    ingredient_list: list[str]
    ratings: dict           # product_id -> score
    retrieved_context: str
    llm_response: str
    error: Optional[str]
    metadata: dict
```

---

## 10. Hybrid RAG Retrieval Flow

```
Query
  │
  ├─1─► PostgreSQL: exact ingredient/product match
  │
  ├─2─► Neo4j: alias resolution (synonyms, INCI names, brand names → canonical)
  │
  ├─3─► Qdrant: semantic vector search (BGE-M3 embeddings)
  │
  └─4─► BGE-Reranker: merge + rerank results by relevance
            │
            ▼
        Top-K results → passed to LLM context
```

---

## 11. Multimodal Pipeline (Async via Kafka)

```
POST /analyze-image
  │
  ├─► Validate file (type, size)
  ├─► Upload to MinIO
  ├─► Publish to Kafka topic: image_analysis_queue
  └─► Return job_id immediately (202 Accepted)

Kafka Consumers (parallel workers):
  ocr_worker  ──► PaddleOCR ──► raw text ──► normalize_ingredients()
  vision_worker ──► LLaVA ──► structured JSON ──► normalize_ingredients()

Normalization:
  raw text/JSON ──► alias resolution (Neo4j) ──► canonical ingredient list
                 ──► publish to analysis_ready_queue
                 ──► LangGraph picks up for rating + explanation
```

---

## 12. LLM Service Rules

**LLM is ONLY used for:**
- Explaining why an ingredient is harmful/beneficial
- Summarizing product safety in plain language
- Answering complex reasoning questions ("why is this bad for sensitive skin?")

**LLM is NEVER used for:**
- Product recommendations (use DB + Rating Engine)
- Ingredient safety lookup (use PostgreSQL rules)
- Anything that has a deterministic answer

### Model Routing
| Complexity | Model | Trigger |
|---|---|---|
| Low | Gemma 2B | Single ingredient explanation |
| Medium | Gemma 9B | Product analysis with context |
| High | Mixtral 8x7B | Multi-product comparison, complex reasoning |

---

## 13. API Design Rules

All routes follow:
- RESTful conventions
- Pydantic v2 request/response models
- No business logic in route handlers (controllers only)
- Structured JSON error responses: `{"error": "...", "code": "...", "details": {}}`
- Correlation ID on every request (middleware-injected)

### Core Endpoints
| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/recommendations` | Get ranked products by category |
| POST | `/api/v1/analyze/text` | Analyze ingredient list as text |
| POST | `/api/v1/analyze/image` | Upload product image for analysis |
| GET | `/api/v1/ingredients/{id}` | Get ingredient detail + safety |
| GET | `/api/v1/products/{id}/rating` | Get product rating by category |
| GET | `/api/v1/jobs/{job_id}` | Poll async image analysis job |

---

## 14. Coding Standards (Non-Negotiable)

- **Language:** Python 3.11+
- **Type hints:** Mandatory on all functions and class attributes
- **Pydantic:** v2 for all data models and validation
- **SQLAlchemy:** 2.0 async style (`async_sessionmaker`, `AsyncSession`)
- **Error handling:** Custom exception hierarchy, never bare `except`
- **Logging:** Structured JSON logging via `structlog`, include `correlation_id`
- **No hardcoding:** All config via environment variables, `.env` file loaded via `pydantic-settings`
- **No business logic in routes:** Routes call controllers, controllers call services
- **Async everywhere:** All I/O must be `async/await` (DB, Redis, Kafka, HTTP)
- **No paid APIs:** Zero external paid services

---

## 15. Environment Variables Reference

```env
# PostgreSQL
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/purescan

# Redis
REDIS_URL=redis://localhost:6379/0

# Qdrant
QDRANT_HOST=localhost
QDRANT_PORT=6333

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password

# Kafka
KAFKA_BOOTSTRAP_SERVERS=localhost:9092
KAFKA_TOPIC_IMAGE_ANALYSIS=image_analysis_queue
KAFKA_TOPIC_ANALYSIS_READY=analysis_ready_queue

# MinIO
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_BUCKET_IMAGES=product-images

# vLLM
VLLM_BASE_URL=http://localhost:8000/v1
VLLM_MODEL_SMALL=google/gemma-2-2b-it
VLLM_MODEL_MEDIUM=google/gemma-2-9b-it
VLLM_MODEL_LARGE=mistralai/Mixtral-8x7B-Instruct-v0.1

# BGE
BGE_EMBEDDING_MODEL=BAAI/bge-m3
BGE_RERANKER_MODEL=BAAI/bge-reranker-v2-m3

# App
APP_ENV=development
LOG_LEVEL=INFO
CORS_ORIGINS=["http://localhost:3000"]
MAX_UPLOAD_SIZE_MB=10
```

---

## 16. Global Constraints (Always Enforce)

1. Never use paid APIs (OpenAI, Cohere, Pinecone, etc.)
2. Never put business logic inside API route handlers
3. Never call LLM for deterministic queries
4. Never block the event loop (all I/O must be async)
5. Never hardcode credentials or configuration
6. Never skip structured logging on service boundaries
7. Never skip input validation (Pydantic models at API boundary)
8. Never create monolithic files — one responsibility per module
9. Always return HTTP 202 + job_id for operations >200ms
10. Always use connection pooling for all external services

---

## 17. Skills Available

Each skill provides detailed instructions for implementing a specific system component. Always consult the relevant skill before generating code.

| Skill File | Purpose |
|---|---|
| `skills/project_bootstrap.md` | Full monorepo scaffolding, DB schema, env setup |
| `skills/api_service.md` | FastAPI app, routes, schemas, middleware, DI |
| `skills/decision_engine.md` | Query classification, routing logic |
| `skills/rating_engine.md` | Deterministic ingredient scoring system |
| `skills/orchestrator.md` | LangGraph workflow, nodes, state, conditional routing |
| `skills/multimodal.md` | Async image pipeline: MinIO → Kafka → OCR/LLaVA → normalize |
| `skills/rag.md` | Hybrid RAG: PostgreSQL + Neo4j + Qdrant + BGE reranker |
| `skills/cache.md` | Redis intent-based caching, key normalization, TTL |
| `skills/llm_service.md` | vLLM client, model routing, prompt templates, retry |
| `skills/data_layer.md` | SQLAlchemy models, repositories, async sessions |
| `skills/infra.md` | Docker Compose, Kubernetes, Prometheus/Grafana |
