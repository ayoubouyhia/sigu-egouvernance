"""Règles métier partagées entre modules : actions, criticité des risques, maîtrise, relances, recalculs IA."""
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from .ml import service
from .models import (
    Action,
    Anomalie,
    Controle,
    Indicateur,
    Notification,
    Procedure,
    Processus,
    Risque,
    maintenant,
)

OUVERTES = ("A_LANCER", "EN_COURS", "A_VALIDER")
SCORE_TEST = {"EFFICACE": 1.0, "PARTIELLEMENT_EFFICACE": 0.5, "INEFFICACE": 0.0}


def niveau_risque(criticite: float) -> str:
    if criticite >= 15:
        return "CRITIQUE"
    if criticite >= 10:
        return "ELEVE"
    if criticite >= 5:
        return "MODERE"
    return "FAIBLE"


def recalculer_maitrise(db: Session, risque_id: int):
    """Maîtrise d'un risque = efficacité moyenne du dernier test de chacun de ses contrôles."""
    r = db.get(Risque, risque_id)
    scores = [SCORE_TEST[c.tests[-1].resultat] for c in db.query(Controle).filter_by(risque_id=risque_id) if c.tests]
    r.maitrise = round(sum(scores) / len(scores), 2) if scores else 0.0
    db.commit()


def nouveau_code_action(db: Session) -> str:
    n = (db.query(func.max(Action.id)).scalar() or 0) + 1
    return f"ACT-{date.today().year}-{n:04d}"


def nouvelle_reference_evenement(db: Session) -> str:
    from .models import Evenement
    n = (db.query(func.max(Evenement.id)).scalar() or 0) + 1
    return f"EVT-{date.today().year}-{n:05d}"


def charges(db: Session) -> Counter:
    return Counter(a.responsable for a in db.query(Action).filter(Action.statut.in_(OUVERTES)))


def evaluer_action(db: Session, a: Action, charge: Counter | None = None):
    if a.statut not in OUVERTES:
        a.risque_retard, a.facteurs = None, None
        return
    charge = charge if charge is not None else charges(db)
    r = service.risque_retard(service.features_action(a, charge[a.responsable], date.today()))
    a.risque_retard, a.facteurs = r["probabilite"], r["facteurs"]


def creer_action(db: Session, origine_type: str, origine_id: int | None, libelle: str, processus_id: int,
                 responsable: str, echeance: date, type_action: str, priorite: str = "MOYENNE") -> Action:
    a = Action(code=nouveau_code_action(db), libelle=libelle, type=type_action, origine_type=origine_type,
               origine_id=origine_id, processus_id=processus_id, responsable=responsable, priorite=priorite,
               date_creation=date.today(), echeance=echeance)
    db.add(a)
    db.flush()
    evaluer_action(db, a)
    db.commit()
    return a


def recalculer_risques_actions(db: Session):
    charge = charges(db)
    for a in db.query(Action).filter(Action.statut.in_(OUVERTES)):
        evaluer_action(db, a, charge)
    db.commit()


def recalculer_anomalies(db: Session):
    db.query(Anomalie).filter(Anomalie.statut == "NOUVELLE").delete()
    deja = {(a.indicateur_id, a.periode) for a in db.query(Anomalie)}
    for k in db.query(Indicateur):
        for a in service.detecter_anomalies([m.periode for m in k.mesures], [m.valeur for m in k.mesures]):
            if (k.id, a["periode"]) not in deja:
                db.add(Anomalie(indicateur_id=k.id, **a))
    db.commit()


def _notifier(db: Session, cle: str, destinataire: str, type_: str, message: str, objet: str) -> int:
    if db.query(Notification).filter_by(cle=cle).first():
        return 0
    db.add(Notification(cle=cle, destinataire=destinataire, type=type_, message=message, objet=objet))
    return 1


def generer_relances(db: Session) -> int:
    """Relances automatiques (CPS : notifications, relances et historiques). Anti-doublon : une par objet et par jour."""
    jour, n = date.today().isoformat(), 0
    for a in db.query(Action).filter(Action.statut.in_(OUVERTES)):
        if a.echeance < date.today():
            n += _notifier(db, f"retard:{a.code}:{jour}", a.responsable, "RETARD",
                           f"L'action {a.code} est échue depuis le {a.echeance.isoformat()} (avancement {round(a.avancement * 100)} %).", a.code)
            a.nb_relances += 1
        elif a.echeance <= date.today() + timedelta(days=7):
            n += _notifier(db, f"echeance:{a.code}:{jour}", a.responsable, "ECHEANCE",
                           f"L'action {a.code} arrive à échéance le {a.echeance.isoformat()}.", a.code)
    for c in db.query(Controle):
        dernier = c.tests[-1].date_test if c.tests else date.today() - timedelta(days=c.frequence_jours + 1)
        if dernier + timedelta(days=c.frequence_jours) < date.today():
            n += _notifier(db, f"controle:{c.code}:{jour}", c.responsable, "CONTROLE_A_TESTER",
                           f"Le contrôle {c.code} n'a pas été testé depuis le {dernier.isoformat()}.", c.code)
    for r in db.query(Risque).filter_by(statut="ACTIF"):
        if r.date_evaluation < date.today() - timedelta(days=365):
            n += _notifier(db, f"risque:{r.code}:{jour}", r.proprietaire, "RISQUE_A_REEVALUER",
                           f"Le risque {r.code} n'a pas été réévalué depuis plus d'un an.", r.code)
    for d in db.query(Procedure).filter_by(statut="PUBLIEE"):
        if d.date_revue and d.date_revue < date.today():
            n += _notifier(db, f"document:{d.reference}:{jour}", d.redacteur, "DOCUMENT_A_REVOIR",
                           f"La procédure {d.reference} v{d.version} a dépassé sa date de revue.", d.reference)
    db.commit()
    return n


def processus_par_code(db: Session) -> dict:
    return {p.code: p for p in db.query(Processus)}


def horodatage():
    return maintenant()
