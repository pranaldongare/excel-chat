"""
FastAPI application entry point for Excel Chat.
Mounts static files, includes API routes, and configures CORS.
"""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routes.upload import router as upload_router
from routes.query import router as query_router

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="Excel Chat — Agentic Data Q&A",
    description="Upload Excel/CSV files and ask questions powered by a local Ollama LLM agent.",
    version="1.0.0",
)

# CORS — allow the local frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(upload_router)
app.include_router(query_router)

# Serve static frontend files
static_dir = BASE_DIR / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

# Ensure uploads directory exists
uploads_dir = BASE_DIR / "data" / "uploads"
uploads_dir.mkdir(parents=True, exist_ok=True)
