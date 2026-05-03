# PureScan AI: Intelligent Ingredient Analysis

PureScan AI is a high-performance, end-to-end pipeline designed to analyze cosmetic and food product labels using advanced OCR and local AI (LLM) research. It helps consumers understand exactly what is in their products by providing detailed safety ratings and benefit explanations.

## 🚀 Key Features

- **Robust OCR Pipeline**: Dual-engine OCR (PaddleOCR with Tesseract fallback) for high accuracy even on mangled labels.
- **Intelligent Ingredient Mapping**: Advanced fuzzy matching (Trigram similarity) to resolve misspelled or fragmented OCR text.
- **Self-Learning AI (Ollama Integration)**: Automatically researches unknown ingredients using local LLMs (Gemma 2) to populate the database.
- **Safety Rating Engine**: Categorizes ingredients into "Flagged" vs. "Clean" with transparent benefit/risk reporting.
- **Admin Verification**: Built-in verification workflow for admin users to confirm AI-generated data.

## 🛠 Tech Stack

- **Backend**: FastAPI (Python 3.11+)
- **Database**: PostgreSQL (Relational), Neo4j (Graph), Qdrant (Vector)
- **Messaging**: Apache Kafka for distributed image processing
- **AI/ML**: Ollama (Local LLM), PaddleOCR, PyTesseract
- **Infrastructure**: Docker & Docker Compose, MinIO (Object Storage), Redis (Caching)

## 📦 Installation & Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/snehal-bagde/pure-scan-ai.git
   cd pure-scan-ai
   ```

2. **Configure Environment**:
   Copy `.env.example` to `.env` and update the local service URLs.

3. **Start Infrastructure**:
   ```bash
   docker-compose -f infra/docker-compose.yml up -d
   ```

4. **Start Local AI (Ollama)**:
   Ensure Ollama is running and the model is pulled:
   ```bash
   ollama run gemma2:2b
   ```

## 🧪 Testing the API

You can test the image analysis pipeline by sending a POST request with an ingredient label photo:

```bash
curl -X POST "http://localhost:8080/api/v1/analyze/image" \
  -F "file=@/path/to/your/image.jpg" \
  -F "category=cosmetic_leave_on" \
  -F "product_name=Sample Product"
```

## 📝 License

This project is licensed under the MIT License.
