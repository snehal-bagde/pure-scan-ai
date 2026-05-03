from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: List[str] = ["http://localhost:3000"]
    max_upload_size_mb: int = 10

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/purescan"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"

    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic_image_analysis: str = "image_analysis_queue"
    kafka_topic_analysis_ready: str = "analysis_ready_queue"

    # MinIO
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket_images: str = "product-images"

    # vLLM
    vllm_base_url: str = "http://localhost:8000/v1"
    vllm_model_small: str = "google/gemma-2-2b-it"
    vllm_model_medium: str = "google/gemma-2-9b-it"
    vllm_model_large: str = "mistralai/Mixtral-8x7B-Instruct-v0.1"

    # BGE Models
    bge_embedding_model: str = "BAAI/bge-m3"
    bge_reranker_model: str = "BAAI/bge-reranker-v2-m3"


settings = Settings()
