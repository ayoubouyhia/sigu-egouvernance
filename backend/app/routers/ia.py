"""Gouvernance de l'IA : registre des modèles, surveillance en production, anomalies, réentraînement."""
import math
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import audit, current_user, require
from ..config import CONFIDENCE_THRESHOLD
from ..database import get_db
from ..ml import service, train
from ..models import Anomalie, Evenement, Processus, Utilisateur, maintenant
from ..services import recalculer_anomalies, recalculer_risques_actions

router = APIRouter(prefix="/ia", tags=["IA et gouvernance des modèles"])


class TexteIn(BaseModel):
    texte: str = Field(min_length=3, max_length=3000)


@router.post("/classer")
def classer(body: TexteIn, db: Session = Depends(get_db), _: Utilisateur = Depends(current_user)):
    """Bac à sable : tester l'affectation automatique sans créer d'événement."""
    r = service.classer_evenement(body.texte)
    noms = {p.code: p.nom for p in db.query(Processus)}
    return {**r, "processus_nom": noms.get(r["processus"]), "top3": [{**t, "nom": noms.get(t["processus"])} for t in r["top3"]]}


@router.get("/modeles")
def modeles(_: Utilisateur = Depends(current_user)):
    return [{k: v for k, v in m.items() if k != "distribution_reference"} for m in service.registre()]


def _psi(ref: dict, obs: dict) -> float:
    """Population Stability Index : < 0,1 stable ; 0,1 à 0,25 à surveiller ; > 0,25 dérive."""
    return round(sum((max(obs.get(c, 0), 1e-4) - max(ref.get(c, 0), 1e-4)) * math.log(max(obs.get(c, 0), 1e-4) / max(ref.get(c, 0), 1e-4))
                     for c in set(ref) | set(obs)), 4)


@router.get("/monitoring")
def monitoring(jours: int = 30, db: Session = Depends(get_db), _: Utilisateur = Depends(current_user)):
    depuis = maintenant() - timedelta(days=jours)
    recents = db.query(Evenement).filter(Evenement.date_declaration >= depuis, Evenement.confiance.isnot(None)).all()
    n = len(recents)
    ref = next((m.get("distribution_reference", {}) for m in service.registre() if m["nom"] == "classifieur_evenements"), {})
    obs = {c: k / n for c, k in Counter(e.processus_predit.code for e in recents if e.processus_predit).items()} if n else {}
    # exactitude terrain : seulement les événements dont un agent a fixé le processus après la prédiction
    qualifies = [e for e in db.query(Evenement).filter(Evenement.processus_id.isnot(None), Evenement.processus_predit_id.isnot(None),
                                                       Evenement.origine != "AUDIT", Evenement.declarant != "Données de démonstration")]
    psi = _psi(ref, obs) if n else None
    return {
        "periode_jours": jours, "volume_predictions": n,
        "confiance_moyenne": round(sum(e.confiance for e in recents) / n, 3) if n else None,
        "taux_faible_confiance": round(sum(1 for e in recents if e.confiance < CONFIDENCE_THRESHOLD) / n, 3) if n else None,
        "seuil_confiance": CONFIDENCE_THRESHOLD,
        "exactitude_terrain": round(sum(1 for e in qualifies if e.processus_id == e.processus_predit_id) / len(qualifies), 3) if qualifies else None,
        "nb_validations_humaines": len(qualifies),
        "psi_distribution": psi,
        "etat_derive": None if psi is None else ("STABLE" if psi < 0.1 else "A_SURVEILLER" if psi < 0.25 else "DERIVE"),
        "distribution": [{"categorie": c, "reference": round(ref.get(c, 0), 3), "observee": round(obs.get(c, 0), 3)}
                         for c in sorted(set(ref) | set(obs))],
    }


@router.get("/anomalies")
def anomalies(db: Session = Depends(get_db), _: Utilisateur = Depends(require("indicateurs"))):
    return [{"id": a.id, "indicateur_id": a.indicateur_id, "indicateur": a.indicateur.nom, "unite": a.indicateur.unite,
             "periode": a.periode.isoformat(), "valeur": a.valeur, "attendu": a.attendu, "score": a.score,
             "explication": a.explication, "statut": a.statut} for a in db.query(Anomalie).order_by(Anomalie.score.desc())]


class StatutAnomalie(BaseModel):
    statut: str = Field(pattern="^(CONFIRMEE|FAUX_POSITIF)$")


@router.patch("/anomalies/{aid}")
def qualifier_anomalie(aid: int, body: StatutAnomalie, request: Request, db: Session = Depends(get_db),
                       user: Utilisateur = Depends(require("indicateurs", "VALIDER"))):
    a = db.get(Anomalie, aid)
    if not a:
        raise HTTPException(404, "Anomalie introuvable")
    a.statut = body.statut
    db.commit()
    audit(db, user.email, "VALIDATION", f"anomalie:{a.id}", {"statut": body.statut}, request)
    return {"id": a.id, "statut": a.statut}


@router.post("/reentrainer")
def reentrainer(request: Request, db: Session = Depends(get_db), user: Utilisateur = Depends(require("administration", "SUPPRIMER"))):
    """Réentraîne les modèles, recharge les artefacts à chaud et recalcule les prédictions stockées."""
    train.main()
    service.recharger()
    recalculer_risques_actions(db)
    recalculer_anomalies(db)
    audit(db, user.email, "REENTRAINEMENT", "modeles", {"versions": [m["version"] for m in service.registre()]}, request)
    return {"ok": True, "modeles": modeles(user)}
