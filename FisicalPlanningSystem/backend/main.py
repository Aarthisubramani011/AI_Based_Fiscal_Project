from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.analysis import router as analysis_router
from app.api.chat import router as chat_router
from dotenv import load_dotenv
import os
from pathlib import Path

# Load .env from the backend directory
env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path)

app = FastAPI(title="FinFis Fiscal Intelligence Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Since it's local dashboard, allow all
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis_router, prefix="/api")
app.include_router(chat_router, prefix="/api")

@app.get("/health")
def health_check():
    return {"status": "operational", "engine": "AntiGravity Phase 2"}

@app.get("/")
def index():
    return {"success": True, "message": "AntiGravity Backend is running active. Please view the dashboard on the frontend (localhost:5173) or navigate to /api/analysis for raw JSON!"}
