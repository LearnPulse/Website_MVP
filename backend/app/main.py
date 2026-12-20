import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import DEFAULT_JWT_SECRET, settings
from app.api.auth_routes import router as auth_router
from app.api.routes import router as api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Cloud Run sets K_SERVICE. With the default key, which is in this repo,
    # anyone could sign a token and log in as any user.
    if os.getenv("K_SERVICE") and settings.jwt_secret_key == DEFAULT_JWT_SECRET:
        raise RuntimeError("Set JWT_SECRET_KEY before deploying")
    yield


app = FastAPI(title="LearnPulse API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(api_router)


@app.get("/health")
def health():
    return {"status": "ok"}
