"""Module 7 (incidents, réclamations, non-conformités) et module 8 (recommandations et plans d'action)."""
import time
from collections import defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import audit, ip_client, require
from ..config import CONFIDENCE_THRESHOLD
from ..crud import proc_label, to_dict
from ..database import get_db
from ..metrics import CONFIANCE, PREDICTIONS, REVUE_HUMAINE
from ..ml import service
from ..models import Action, Evenement, Processus, Utilisateur, maintenant
from ..services import (
    OUVERTES,
    creer_action,
    evaluer_action,
    generer_relances,
    nouvelle_reference_evenement,
)

router = APIRouter(tags=["Événements et plans d'action"])


# ================================================================ Module 7
def ser_evenement(e: Evenement) -> dict:
    return {**to_dict(e), **proc_label(e.processus),
            "processus_predit_code": e.processus_predit.code if e.processus_predit else None,
            "processus_predit_nom": e.processus_predit.nom if e.processus_predit else None}


def _enregistrer(db: Session, texte: str, type_: str, origine: str, declarant: str) -> Evenement:
    texte = texte.strip()
    depuis = maintenant() - timedelta(hours=24)
    if db.query(Evenement).filter(Evenement.texte == texte, Evenement.date_declaration >= depuis).first():
        raise HTTPException(409, "Doublon : un événement identique a déjà été déclaré dans les dernières 24 heures")
    pred = service.classer_evenement(texte)
    proc = db.query(Processus).filter_by(code=pred["processus"]).first()
    a_qualifier = pred["confiance"] < CONFIDENCE_THRESHOLD
    PREDICTIONS.labels("classifieur_evenements", pred["processus"]).inc()
    CONFIANCE.observe(pred["confiance"])
    if a_qualifier:
        REVUE_HUMAINE.inc()
    e = Evenement(reference=nouvelle_reference_evenement(db), type=type_, origine=origine, texte=texte,
                  processus_predit_id=proc.id if proc else None, processus_id=None if a_qualifier else (proc.id if proc else None),
                  confiance=pred["confiance"], modele_version=service.version_modele("classifieur_evenements"),
                  gravite=pred["gravite"], statut="A_QUALIFIER" if a_qualifier else "DECLARE", declarant=declarant)
    db.add(e)
    db.commit()
    return e


class DeclarationPublique(BaseModel):
    texte: str = Field(min_length=15, max_length=3000, description="Description de la réclamation")


_FENETRE: dict[str, list[float]] = defaultdict(list)


def limiter_debit(request: Request, max_req: int = 5, fenetre_s: int = 60):
    """Limitation de débit du portail public (OWASP : abus d'API, spam)."""
    ip, now = ip_client(request) or "?", time.time()
    _FENETRE[ip] = [t for t in _FENETRE[ip] if now - t < fenetre_s]
    if len(_FENETRE[ip]) >= max_req:
        raise HTTPException(429, "Trop de demandes : réessayez dans une minute")
    _FENETRE[ip].append(now)


@router.post("/public/reclamations", status_code=201)
def declarer_public(body: DeclarationPublique, request: Request, db: Session = Depends(get_db)):
    """Portail investisseur : aucune donnée personnelle collectée (loi 09-08)."""
    limiter_debit(request)
    e = _enregistrer(db, body.texte, "RECLAMATION", "INVESTISSEUR", "Portail investisseur")
    return {"numero_suivi": e.reference, "statut": e.statut, "gravite": e.gravite,
            "service": e.processus.nom if e.processus else "En cours d'orientation par un agent"}


@router.get("/public/reclamations/{reference}")
def suivre_public(reference: str, request: Request, db: Session = Depends(get_db)):
    limiter_debit(request, max_req=20)
    e = db.query(Evenement).filter_by(reference=reference.strip().upper(), origine="INVESTISSEUR").first()
    if not e:
        raise HTTPException(404, "Numéro de suivi inconnu")
    return {"numero_suivi": e.reference, "statut": e.statut, "date": e.date_declaration.isoformat(timespec="minutes"),
            "service": e.processus.nom if e.processus else "En cours d'orientation"}


class EvenementIn(BaseModel):
    type: str = Field(pattern="^(INCIDENT|RECLAMATION|NON_CONFORMITE)$")
    origine: str = Field("INTERNE", pattern="^(INVESTISSEUR|INTERNE|AUDIT|PARTENAIRE)$")
    texte: str = Field(min_length=15, max_length=3000)


@router.post("/evenements", status_code=201)
def declarer(body: EvenementIn, request: Request, db: Session = Depends(get_db),
             user: Utilisateur = Depends(require("evenements", "CREER"))):
    e = _enregistrer(db, body.texte, body.type, body.origine, user.nom)
    audit(db, user.email, "CREATION", f"evenement:{e.reference}", {"type": e.type}, request)
    return ser_evenement(e)


@router.get("/evenements")
def lister(statut: str | None = None, type: str | None = None, db: Session = Depends(get_db),
           _: Utilisateur = Depends(require("evenements"))):
    q = db.query(Evenement)
    if statut:
        q = q.filter(Evenement.statut == statut)
    if type:
        q = q.filter(Evenement.type == type)
    return [ser_evenement(e) for e in q.order_by(Evenement.date_declaration.desc()).limit(300)]


class Qualification(BaseModel):
    processus_id: int | None = None
    gravite: str | None = Field(None, pattern="^(MINEURE|MAJEURE|CRITIQUE)$")
    statut: str | None = Field(None, pattern="^(EN_TRAITEMENT|CLOTURE)$")
    analyse_causes: str | None = Field(None, max_length=4000)
    action: "ActionIn | None" = None


@router.patch("/evenements/{eid}")
def qualifier(eid: int, body: Qualification, request: Request, db: Session = Depends(get_db),
              user: Utilisateur = Depends(require("evenements", "MODIFIER"))):
    e = db.get(Evenement, eid)
    if not e:
        raise HTTPException(404, "Événement introuvable")
    if body.processus_id:
        e.processus_id = body.processus_id
        if e.statut in ("A_QUALIFIER", "DECLARE"):
            e.statut = "EN_TRAITEMENT"
    if body.gravite:
        e.gravite = body.gravite
    if body.analyse_causes is not None:
        e.analyse_causes = body.analyse_causes
    if body.statut:
        if body.statut == "CLOTURE" and not e.processus_id:
            raise HTTPException(422, "Affectez un processus avant de clôturer")
        e.statut = body.statut
        if body.statut == "CLOTURE":
            e.date_cloture = maintenant()
    db.commit()
    code = None
    if body.action:
        a = creer_action(db, "EVENEMENT", e.id, body.action.libelle, e.processus_id or body.action.processus_id,
                         body.action.responsable, body.action.echeance, "CORRECTIVE", body.action.priorite)
        code = a.code
    audit(db, user.email, "MODIFICATION", f"evenement:{e.reference}", {**body.model_dump(exclude_none=True, exclude={"action"}),
                                                                         "action": code}, request)
    return ser_evenement(e)


# ================================================================ Module 8
class ActionIn(BaseModel):
    libelle: str = Field(min_length=5, max_length=1000)
    type: str = Field("CORRECTIVE", pattern="^(CORRECTIVE|PREVENTIVE|AMELIORATION|TRAITEMENT_RISQUE|RECOMMANDATION)$")
    processus_id: int = 1
    responsable: str = Field(min_length=2, max_length=120)
    echeance: date
    priorite: str = Field("MOYENNE", pattern="^(BASSE|MOYENNE|HAUTE)$")


Qualification.model_rebuild()


def ser_action(a: Action) -> dict:
    retard = a.statut in OUVERTES and a.echeance < date.today()
    return {**to_dict(a), **proc_label(a.processus), "en_retard": retard,
            "jours_retard": (date.today() - a.echeance).days if retard else 0,
            "niveau_risque_retard": None if a.risque_retard is None else
            ("ELEVE" if a.risque_retard >= 0.7 else "MODERE" if a.risque_retard >= 0.45 else "FAIBLE")}


@router.get("/actions")
def actions(statut: str | None = None, origine: str | None = None, db: Session = Depends(get_db),
            _: Utilisateur = Depends(require("actions"))):
    q = db.query(Action)
    if statut == "OUVERTES":
        q = q.filter(Action.statut.in_(OUVERTES))
    elif statut:
        q = q.filter(Action.statut == statut)
    if origine:
        q = q.filter(Action.origine_type == origine)
    return sorted((ser_action(a) for a in q), key=lambda a: (-(a["risque_retard"] or -1), a["echeance"]))


@router.post("/actions", status_code=201)
def creer(body: ActionIn, request: Request, db: Session = Depends(get_db),
          user: Utilisateur = Depends(require("actions", "CREER"))):
    if body.echeance < date.today():
        raise HTTPException(422, "L'échéance ne peut pas être dans le passé")
    a = creer_action(db, "REVUE", None, body.libelle, body.processus_id, body.responsable, body.echeance, body.type, body.priorite)
    audit(db, user.email, "CREATION", f"action:{a.code}", None, request)
    return ser_action(a)


class Avancement(BaseModel):
    avancement: float | None = Field(None, ge=0, le=1)
    echeance: date | None = None
    justificatif: str | None = Field(None, max_length=4000)
    statut: str | None = Field(None, pattern="^(EN_COURS|A_VALIDER|ANNULEE)$")


@router.patch("/actions/{aid}")
def avancer(aid: int, body: Avancement, request: Request, db: Session = Depends(get_db),
            user: Utilisateur = Depends(require("actions", "MODIFIER"))):
    a = db.get(Action, aid)
    if not a:
        raise HTTPException(404, "Action introuvable")
    if a.statut == "CLOTUREE":
        raise HTTPException(409, "Action clôturée : modification impossible")
    if body.statut == "A_VALIDER" and not (body.justificatif or a.justificatif):
        raise HTTPException(422, "Un justificatif est obligatoire pour demander la clôture")
    avant = {"avancement": a.avancement, "statut": a.statut, "risque": a.risque_retard}
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(a, k, v)
    if a.statut == "A_LANCER" and a.avancement > 0:
        a.statut = "EN_COURS"
    if a.statut == "A_VALIDER":
        a.avancement = 1.0
    evaluer_action(db, a)
    db.commit()
    audit(db, user.email, "MODIFICATION", f"action:{a.code}", {"avant": avant, "apres": body.model_dump(exclude_none=True, mode="json"),
                                                               "risque_apres": a.risque_retard}, request)
    return ser_action(a)


class Cloture(BaseModel):
    decision: str = Field(pattern="^(VALIDER|REFUSER)$")
    efficacite: str | None = Field(None, pattern="^(EFFICACE|NON_EFFICACE)$")
    commentaire: str = Field("", max_length=2000)


@router.post("/actions/{aid}/cloture")
def valider_cloture(aid: int, body: Cloture, request: Request, db: Session = Depends(get_db),
                    user: Utilisateur = Depends(require("actions", "VALIDER"))):
    """Validation de clôture par un valideur distinct du responsable (séparation des tâches)."""
    a = db.get(Action, aid)
    if not a or a.statut != "A_VALIDER":
        raise HTTPException(409, "Seule une action « à valider » peut être clôturée")
    if user.nom == a.responsable:
        raise HTTPException(403, "Le responsable de l'action ne peut pas valider sa propre clôture")
    if body.decision == "VALIDER":
        if a.type == "CORRECTIVE" and not body.efficacite:
            raise HTTPException(422, "ISO 9001 § 10.2 : l'efficacité d'une action corrective doit être évaluée")
        a.statut, a.valide_par, a.date_cloture, a.efficacite = "CLOTUREE", user.nom, date.today(), body.efficacite
    else:
        a.statut = "EN_COURS"
        a.avancement = min(a.avancement, 0.8)
    evaluer_action(db, a)
    db.commit()
    audit(db, user.email, "VALIDATION", f"action:{a.code}", body.model_dump(), request)
    return ser_action(a)


@router.post("/relances")
def relancer(request: Request, db: Session = Depends(get_db), user: Utilisateur = Depends(require("actions", "VALIDER"))):
    n = generer_relances(db)
    audit(db, user.email, "RELANCES", "notifications", {"nouvelles": n}, request)
    return {"nouvelles_notifications": n, "date": datetime.now().isoformat(timespec="minutes")}
