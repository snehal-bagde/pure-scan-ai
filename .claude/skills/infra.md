# Skill: Infrastructure Setup

## Role
You are setting up the **complete production infrastructure** for PureScan AI using Docker and Kubernetes. All services are open-source. No paid managed services.

---

## Local Development Stack (infra/docker-compose.yml)

```yaml
version: "3.9"

services:
  # ─── Databases ───────────────────────────────────────────
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: purescan
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    command: redis-server --maxmemory 512mb --maxmemory-policy allkeys-lru
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      retries: 5

  # ─── Vector DB ───────────────────────────────────────────
  qdrant:
    image: qdrant/qdrant:v1.12.0
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - qdrant_data:/qdrant/storage

  # ─── Graph DB ────────────────────────────────────────────
  neo4j:
    image: neo4j:5.25-community
    environment:
      NEO4J_AUTH: neo4j/password
      NEO4J_PLUGINS: '["apoc"]'
      NEO4J_dbms_memory_heap_initial__size: 512m
      NEO4J_dbms_memory_heap_max__size: 1G
    ports:
      - "7474:7474"
      - "7687:7687"
    volumes:
      - neo4j_data:/data
      - neo4j_logs:/logs

  # ─── Message Broker ──────────────────────────────────────
  zookeeper:
    image: confluentinc/cp-zookeeper:7.7.0
    environment:
      ZOOKEEPER_CLIENT_PORT: 2181
    volumes:
      - zookeeper_data:/var/lib/zookeeper/data

  kafka:
    image: confluentinc/cp-kafka:7.7.0
    depends_on:
      - zookeeper
    ports:
      - "9092:9092"
    environment:
      KAFKA_BROKER_ID: 1
      KAFKA_ZOOKEEPER_CONNECT: zookeeper:2181
      KAFKA_ADVERTISED_LISTENERS: PLAINTEXT://localhost:9092
      KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR: 1
      KAFKA_AUTO_CREATE_TOPICS_ENABLE: "true"
    volumes:
      - kafka_data:/var/lib/kafka/data

  # ─── Object Storage ──────────────────────────────────────
  minio:
    image: minio/minio:RELEASE.2024-11-07T00-52-20Z
    command: server /data --console-address ":9001"
    environment:
      MINIO_ROOT_USER: minioadmin
      MINIO_ROOT_PASSWORD: minioadmin
    ports:
      - "9000:9000"
      - "9001:9001"
    volumes:
      - minio_data:/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 10s

  # ─── Monitoring ──────────────────────────────────────────
  prometheus:
    image: prom/prometheus:v2.55.0
    ports:
      - "9090:9090"
    volumes:
      - ./monitoring/prometheus.yml:/etc/prometheus/prometheus.yml
      - prometheus_data:/prometheus

  grafana:
    image: grafana/grafana:11.3.0
    depends_on:
      - prometheus
    ports:
      - "3001:3000"
    environment:
      GF_SECURITY_ADMIN_PASSWORD: admin
    volumes:
      - grafana_data:/var/lib/grafana

  # ─── Application ─────────────────────────────────────────
  api:
    build:
      context: ..
      dockerfile: infra/Dockerfile.api
    ports:
      - "8080:8080"
    env_file: ../.env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    command: uvicorn api.main:app --host 0.0.0.0 --port 8080 --reload

  ocr_worker:
    build:
      context: ..
      dockerfile: infra/Dockerfile.worker
    env_file: ../.env
    depends_on:
      - kafka
      - redis
      - minio
    command: python -m workers.ocr_worker

  vision_worker:
    build:
      context: ..
      dockerfile: infra/Dockerfile.worker
    env_file: ../.env
    depends_on:
      - kafka
      - redis
      - minio
    command: python -m workers.vision_worker

volumes:
  postgres_data:
  redis_data:
  qdrant_data:
  neo4j_data:
  neo4j_logs:
  zookeeper_data:
  kafka_data:
  minio_data:
  prometheus_data:
  grafana_data:
```

---

## Dockerfile: API (infra/Dockerfile.api)

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN adduser --disabled-password --gecos "" appuser
USER appuser

EXPOSE 8080
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "4"]
```

---

## Dockerfile: Worker (infra/Dockerfile.worker)

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN adduser --disabled-password --gecos "" worker
USER worker

CMD ["python", "-m", "workers.ocr_worker"]
```

---

## Prometheus Config (infra/monitoring/prometheus.yml)

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: "purescan-api"
    static_configs:
      - targets: ["api:8080"]
    metrics_path: /metrics

  - job_name: "redis"
    static_configs:
      - targets: ["redis-exporter:9121"]

  - job_name: "postgres"
    static_configs:
      - targets: ["postgres-exporter:9187"]

  - job_name: "kafka"
    static_configs:
      - targets: ["kafka-exporter:9308"]
```

---

## Kubernetes: API Deployment (infra/k8s/api-deployment.yaml)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: purescan-api
  namespace: purescan
spec:
  replicas: 3
  selector:
    matchLabels:
      app: purescan-api
  template:
    metadata:
      labels:
        app: purescan-api
    spec:
      containers:
        - name: api
          image: purescan/api:latest
          ports:
            - containerPort: 8080
          envFrom:
            - secretRef:
                name: purescan-secrets
            - configMapRef:
                name: purescan-config
          resources:
            requests:
              memory: "512Mi"
              cpu: "250m"
            limits:
              memory: "1Gi"
              cpu: "1"
          livenessProbe:
            httpGet:
              path: /health
              port: 8080
            initialDelaySeconds: 15
            periodSeconds: 10
          readinessProbe:
            httpGet:
              path: /health
              port: 8080
            initialDelaySeconds: 5
            periodSeconds: 5
---
apiVersion: v1
kind: Service
metadata:
  name: purescan-api-svc
  namespace: purescan
spec:
  selector:
    app: purescan-api
  ports:
    - protocol: TCP
      port: 80
      targetPort: 8080
  type: ClusterIP
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: purescan-api-hpa
  namespace: purescan
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: purescan-api
  minReplicas: 2
  maxReplicas: 20
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
```

---

## Kubernetes: Worker Deployment (infra/k8s/worker-deployment.yaml)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: purescan-ocr-worker
  namespace: purescan
spec:
  replicas: 2
  selector:
    matchLabels:
      app: purescan-ocr-worker
  template:
    metadata:
      labels:
        app: purescan-ocr-worker
    spec:
      containers:
        - name: ocr-worker
          image: purescan/worker:latest
          command: ["python", "-m", "workers.ocr_worker"]
          envFrom:
            - secretRef:
                name: purescan-secrets
            - configMapRef:
                name: purescan-config
          resources:
            requests:
              memory: "1Gi"
              cpu: "500m"
            limits:
              memory: "4Gi"
              cpu: "2"
```

---

## Kubernetes: Redis (infra/k8s/redis.yaml)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: redis
  namespace: purescan
spec:
  replicas: 1
  selector:
    matchLabels:
      app: redis
  template:
    metadata:
      labels:
        app: redis
    spec:
      containers:
        - name: redis
          image: redis:7-alpine
          args: ["--maxmemory", "2gb", "--maxmemory-policy", "allkeys-lru"]
          ports:
            - containerPort: 6379
          resources:
            requests:
              memory: "256Mi"
            limits:
              memory: "2.5Gi"
---
apiVersion: v1
kind: Service
metadata:
  name: redis-svc
  namespace: purescan
spec:
  selector:
    app: redis
  ports:
    - port: 6379
  type: ClusterIP
```

---

## Kubernetes: Namespace (infra/k8s/namespace.yaml)

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: purescan
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: purescan-config
  namespace: purescan
data:
  APP_ENV: "production"
  LOG_LEVEL: "INFO"
  QDRANT_HOST: "qdrant-svc"
  QDRANT_PORT: "6333"
  KAFKA_BOOTSTRAP_SERVERS: "kafka-svc:9092"
  MINIO_ENDPOINT: "minio-svc:9000"
```

---

## Grafana Dashboard Panels (infra/monitoring/grafana-dashboard.json)

Key panels to include:
1. **API Request Rate** — `rate(http_requests_total[5m])`
2. **API P99 Latency** — `histogram_quantile(0.99, http_request_duration_seconds_bucket)`
3. **Cache Hit Rate** — `rate(cache_hits_total[5m]) / rate(cache_requests_total[5m])`
4. **LLM Call Rate** — `rate(llm_requests_total[5m])`
5. **Kafka Consumer Lag** — per worker group
6. **Error Rate** — `rate(http_requests_total{status=~"5.."}[5m])`

---

## Rules for This Skill

- All services run in Docker — no bare-metal setup
- All secrets via env vars / Kubernetes secrets — never in code
- Health checks required on all stateful services
- HPA configured for API pod (scale on CPU 70%)
- Worker pods scale on Kafka consumer lag (KEDA in production)
- GPU nodes labeled `workload=gpu` for vLLM and LLaVA pods
- Persistent volumes for all stateful services (postgres, qdrant, neo4j, kafka, minio)
