"""SIGU – Plateforme intégrée GRC + SMQ du CRI Souss-Massa : API principale."""
import json
import logging
import logging.handlers
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import jwt
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.responses import Response

from .config import CORS_ORIGINS, JWT_ALGO, SECRET_KEY, SEED_ON_STARTUP
from .database import Base, engine
from .metrics import HTTP_LATENCY, HTTP_REQUESTS
from .ml import service
from .routers import admin, auth_routes, grc, ia, pilotage, suivi

logging.basicConfig(level=logging.INFO, format='{"ts":"%(asctime)s","niveau":"%(levelname)s","msg":"%(message)s"}')
log = logging.getLogger("sigu")

# Journal d'accès API (CPS exigence 26) : un fichier par jour, 400 jours conservés (> 12 mois)
LOG_DIR = Path(os.getenv("LOG_DIR", Path(__file__).resolve().parent.parent / "logs"))
LOG_DIR.mkdir(parents=True, exist_ok=True)
acces = logging.getLogger("sigu.acces")
acces.propagate = False
_h = logging.handlers.TimedRotatingFileHandler(LOG_DIR / "acces.log", when="midnight", backupCount=400, encoding="utf-8")
_h.setFormatter(logging.Formatter("%(message)s"))
acces.addHandler(_h)
acces.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not service.modeles_disponibles():
        log.info("Artefacts absents : entraînement initial des modèles")
        from .ml import train
        train.main()
    Base.metadata.create_all(engine)
    if SEED_ON_STARTUP:
        from .seed import init_db
        init_db()
    log.info("SIGU prêt")
    yield


app = FastAPI(
    title="SIGU – Plateforme intégrée GRC et SMQ du CRI Souss-Massa",
    version="2.0.0",
    description="Système intelligent de pilotage, de suivi et d'évaluation de la gouvernance (AOO n° 06/2026/CRISM) : "
                "processus et procédures, risques, contrôle interne, audits, organes de gouvernance, conformité, "
                "incidents et réclamations, plans d'action, SMQ ISO 9001, tableaux de bord, administration.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])


def _acteur(request: Request) -> str:
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        try:
            return jwt.decode(h[7:], SECRET_KEY, algorithms=[JWT_ALGO]).get("sub", "?")
        except jwt.PyJWTError:
            return "jeton-invalide"
    return "anonyme"


@app.middleware("http")
async def journaliser_et_mesurer(request: Request, call_next):
    debut = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("Erreur non gérée sur %s %s", request.method, request.url.path)
        response = JSONResponse({"detail": "Erreur interne"}, status_code=500)  # aucun détail technique exposé
    duree = time.perf_counter() - debut
    route = request.scope.get("route")
    chemin = route.path if route else "non_routee"
    HTTP_REQUESTS.labels(request.method, chemin, response.status_code).inc()
    HTTP_LATENCY.labels(chemin).observe(duree)
    if request.url.path.startswith("/api"):
        acces.info(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "ip": request.client.host if request.client else None,
                               "acteur": _acteur(request), "methode": request.method, "chemin": request.url.path,
                               "statut": response.status_code, "ms": round(duree * 1000, 1)}, ensure_ascii=False))
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


for r in (auth_routes, grc, suivi, pilotage, admin, ia):
    app.include_router(r.router, prefix="/api/v1")


@app.get("/health", tags=["Exploitation"])
def health():
    """Sonde de disponibilité (healthcheck Docker, supervision 24/7)."""
    with engine.connect() as c:
        c.execute(text("SELECT 1"))
    return {"statut": "ok", "modeles": [m["nom"] + ":" + m["version"] for m in service.registre()]}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
