import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.models.db import init_db
from app.api.routes import router

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="AI Governance Research & Assessment API",
    description="Assesses AI use cases against governance dimensions, grounded in retrieved regulatory evidence.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten for real deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


# Serve the minimal frontend
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
