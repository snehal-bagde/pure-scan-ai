from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from core.config import settings

from api.middlewares.logging_middleware import CorrelationIdMiddleware
from api.middlewares.rate_limit_middleware import RateLimitMiddleware

from api.routes import recommendations, analyze_text, analyze_image


def create_app() -> FastAPI:
    app = FastAPI(
        title="PureScan AI",
        description="Ingredient analysis and recommendation platform",
        version="1.0.0",
    )

    # Middlewares
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(RateLimitMiddleware)

    # Routes
    app.include_router(recommendations.router, prefix="/api/v1")
    app.include_router(analyze_text.router, prefix="/api/v1")
    app.include_router(analyze_image.router, prefix="/api/v1")

    @app.on_event("startup")
    async def startup_event():
        from services.vision.minio_service import MinIOService
        MinIOService().ensure_bucket()

    @app.get("/health", tags=["system"])
    async def health_check():
        return {"status": "ok", "version": app.version}

    return app


app = create_app()
