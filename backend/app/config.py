"""Configuration centralisée (12-factor : tout passe par variables d'environnement)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'sigu.db'}")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-a-changer-en-production")
JWT_ALGO = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
ARTIFACTS_DIR = Path(os.getenv("ARTIFACTS_DIR", BASE_DIR / "artifacts"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(",")
SEED_ON_STARTUP = os.getenv("SEED_ON_STARTUP", "true").lower() == "true"
# Seuil sous lequel une prédiction de classification est envoyée en revue humaine
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.55"))
