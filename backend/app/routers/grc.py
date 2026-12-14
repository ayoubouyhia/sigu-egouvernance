"""Modules GRC et référentiels communs : processus et procédures, risques, contrôle interne, audits,
organes de gouvernance, conformité. Toute recommandation ou décision se transforme en action du
référentiel commun des plans d'action (pas de référentiel parallèle)."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import audit, require
from ..crud import commit_ou_doublon, crud, proc_label, to_dict
from ..database import get_db
from ..models import (
    Action,
    Audit,
    Constat,
    Controle,
    Decision,
    Evenement,
    Exigence,
    Indicateur,
    Instance,
    Procedure,
    Processus,
    Reunion,
    Risque,
    TestControle,
    Utilisateur,
)
from ..services import creer_action, niveau_risque, recalculer_maitrise

router = APIRouter(tags=["GRC et référentiels communs"])
CODE = r"^[A-Z0-9-]{2,16}$"


class ActionOrigineIn(BaseModel):
    libelle: str = Field(min_length=5, max_length=1000)
    responsable: str = Field(min_length=2, max_length=120)
    echeance: date
    priorite: str = Field("MOYENNE", pattern="^(BASSE|MOYENNE|HAUTE)$")


# ================================================================ Module 1 : processus et procédures
class ProcessusIn(BaseModel):
    code: str = Field(pattern=CODE, description="Code unique, ex. R02")
    nom: str = Field(min_length=3, max_length=160)
    type: str = Field(pattern="^(MANAGEMENT|REALISATION|SUPPORT)$")
    finalite: str = Field("", max_length=1000)
    pilote_id: int | None = None
    entite_id: int | None = None
    entrees: str = Field("", max_length=1000)
    sorties: str = Field("", max_length=1000)
    interactions: list[str] = []


class ProcessusMaj(BaseModel):
    nom: str | None = Field(None, min_length=3, max_length=160)
    finalite: str | None = Field(None, max_length=1000)
    pilote_id: int | None = None
    entrees: str | None = None
    sorties: str | None = None
    interactions: list[str] | None = None


def ser_processus(p: Processus) -> dict:
    return {**to_dict(p), "pilote": p.pilote.nom if p.pilote else None, "entite": p.entite.nom if p.entite else None}


crud(router, "/processus", Processus, "processus", ProcessusIn, ProcessusMaj, ser_processus, Processus.code)


@router.get("/cartographie")
def cartographie(db: Session = Depends(get_db), _: Utilisateur = Depends(require("processus"))):
    """Cartographie + relations de chaque processus avec les autres objets (vérification d'intégration GRC/SMQ)."""
    def compte(model, col, pid, *cond):
        return db.query(model).filter(col == pid, *cond).count()
    out = []
    for p in db.query(Processus).order_by(Processus.code):
        risques = db.query(Risque).filter_by(processus_id=p.id).all()
        out.append({**ser_processus(p), "relations": {
            "procedures": compte(Procedure, Procedure.processus_id, p.id, Procedure.statut == "PUBLIEE"),
            "risques": len(risques),
            "risques_critiques": sum(1 for r in risques if niveau_risque(r.probabilite * r.impact) == "CRITIQUE"),
            "controles": compte(Controle, Controle.processus_id, p.id),
            "audits": compte(Audit, Audit.processus_id, p.id),
            "exigences": compte(Exigence, Exigence.processus_id, p.id),
            "evenements_ouverts": compte(Evenement, Evenement.processus_id, p.id, Evenement.statut != "CLOTURE"),
            "actions_ouvertes": compte(Action, Action.processus_id, p.id, Action.statut.in_(["A_LANCER", "EN_COURS", "A_VALIDER"])),
            "indicateurs": compte(Indicateur, Indicateur.processus_id, p.id),
        }})
    return out


class ProcedureIn(BaseModel):
    reference: str = Field(pattern=r"^[A-Z0-9-]{3,30}$")
    titre: str = Field(min_length=5, max_length=200)
    type_document: str = Field("PROCEDURE", pattern="^(PROCEDURE|INSTRUCTION|FORMULAIRE|POLITIQUE|MANUEL)$")
    processus_id: int
    resume: str = Field("", max_length=4000)
    redacteur: str = Field(min_length=2, max_length=120)


class ProcedureMaj(BaseModel):
    titre: str | None = Field(None, min_length=5, max_length=200)
    resume: str | None = Field(None, max_length=4000)
    motif_revision: str | None = Field(None, max_length=1000)


def ser_procedure(d: Procedure) -> dict:
    return {**to_dict(d), **proc_label(d.processus)}


def _premiere_version(db: Session, data: dict) -> dict:
    if db.query(Procedure).filter_by(reference=data["reference"]).first():
        raise HTTPException(409, "Doublon : cette référence existe déjà, créez une nouvelle version")
    return {**data, "version": 1, "statut": "BROUILLON"}


crud(router, "/procedures", Procedure, "processus", ProcedureIn, ProcedureMaj, ser_procedure,
     Procedure.reference, journaliser_consultation=True, avant_creation=_premiere_version)


@router.get("/procedures-historique/{reference}")
def historique_versions(reference: str, request: Request, db: Session = Depends(get_db),
                        user: Utilisateur = Depends(require("processus"))):
    audit(db, user.email, "CONSULTATION", f"procedure:{reference}:historique", request=request)
    return [ser_procedure(d) for d in db.query(Procedure).filter_by(reference=reference).order_by(Procedure.version)]


@router.post("/procedures/{pid}/nouvelle-version", status_code=201)
def nouvelle_version(pid: int, body: ProcedureMaj, request: Request, db: Session = Depends(get_db),
                     user: Utilisateur = Depends(require("processus", "MODIFIER"))):
    src = db.get(Procedure, pid)
    if not src:
        raise HTTPException(404, "Introuvable")
    if db.query(Procedure).filter_by(reference=src.reference).filter(Procedure.statut.in_(["BROUILLON", "EN_VALIDATION"])).first():
        raise HTTPException(409, "Une version de travail existe déjà pour cette référence")
    derniere = max(v.version for v in db.query(Procedure).filter_by(reference=src.reference))
    nv = Procedure(reference=src.reference, titre=body.titre or src.titre, type_document=src.type_document,
                   processus_id=src.processus_id, version=derniere + 1, statut="BROUILLON",
                   resume=body.resume or src.resume, motif_revision=body.motif_revision or "", redacteur=user.nom)
    db.add(nv)
    commit_ou_doublon(db)
    audit(db, user.email, "CREATION", f"procedure:{nv.reference}:v{nv.version}", {"motif": nv.motif_revision}, request)
    return ser_procedure(nv)


@router.post("/procedures/{pid}/soumettre")
def soumettre(pid: int, request: Request, db: Session = Depends(get_db),
              user: Utilisateur = Depends(require("processus", "MODIFIER"))):
    d = db.get(Procedure, pid)
    if not d or d.statut != "BROUILLON":
        raise HTTPException(409, "Seul un brouillon peut être soumis à validation")
    d.statut = "EN_VALIDATION"
    db.commit()
    audit(db, user.email, "MODIFICATION", f"procedure:{d.reference}:v{d.version}", {"statut": "EN_VALIDATION"}, request)
    return ser_procedure(d)


@router.post("/procedures/{pid}/publier")
def publier(pid: int, request: Request, db: Session = Depends(get_db),
            user: Utilisateur = Depends(require("processus", "PUBLIER"))):
    """Circuit de validation : brouillon → en validation → publiée ; la version publiée précédente est archivée."""
    d = db.get(Procedure, pid)
    if not d or d.statut != "EN_VALIDATION":
        raise HTTPException(409, "Seule une version en validation peut être publiée")
    for ancienne in db.query(Procedure).filter_by(reference=d.reference, statut="PUBLIEE"):
        ancienne.statut = "ARCHIVEE"
    d.statut, d.approbateur, d.date_publication = "PUBLIEE", user.nom, date.today()
    d.date_revue = date.today() + timedelta(days=730)
    db.commit()
    audit(db, user.email, "PUBLICATION", f"procedure:{d.reference}:v{d.version}", request=request)
    return ser_procedure(d)


# ================================================================ Module 2 : risques
class RisqueIn(BaseModel):
    code: str = Field(pattern=CODE)
    libelle: str = Field(min_length=5, max_length=240)
    categorie: str = Field(pattern="^(STRATEGIQUE|OPERATIONNEL|CONFORMITE|FINANCIER|SI|REPUTATION)$")
    processus_id: int
    causes: str = Field("", max_length=2000)
    consequences: str = Field("", max_length=2000)
    probabilite: int = Field(ge=1, le=5)
    impact: int = Field(ge=1, le=5)
    proprietaire: str = Field(min_length=2, max_length=120)
    strategie: str = Field("REDUIRE", pattern="^(REDUIRE|ACCEPTER|TRANSFERER|EVITER)$")
    date_evaluation: date = Field(default_factory=date.today)


class RisqueMaj(BaseModel):
    libelle: str | None = Field(None, min_length=5, max_length=240)
    probabilite: int | None = Field(None, ge=1, le=5)
    impact: int | None = Field(None, ge=1, le=5)
    strategie: str | None = Field(None, pattern="^(REDUIRE|ACCEPTER|TRANSFERER|EVITER)$")
    proprietaire: str | None = None
    date_evaluation: date | None = None
    statut: str | None = Field(None, pattern="^(ACTIF|CLOS)$")


def ser_risque(r: Risque) -> dict:
    brute = r.probabilite * r.impact
    residuelle = round(brute * (1 - 0.6 * r.maitrise), 1)  # les contrôles réduisent au plus 60 % de la criticité
    return {**to_dict(r), **proc_label(r.processus), "criticite_brute": brute, "niveau_brut": niveau_risque(brute),
            "criticite_residuelle": residuelle, "niveau_residuel": niveau_risque(residuelle)}


crud(router, "/risques", Risque, "risques", RisqueIn, RisqueMaj, ser_risque, Risque.code)


@router.post("/risques/{rid}/plan-traitement", status_code=201)
def plan_traitement(rid: int, body: ActionOrigineIn, request: Request, db: Session = Depends(get_db),
                    user: Utilisateur = Depends(require("risques", "MODIFIER"))):
    r = db.get(Risque, rid)
    if not r:
        raise HTTPException(404, "Risque introuvable")
    a = creer_action(db, "RISQUE", r.id, body.libelle, r.processus_id, body.responsable, body.echeance,
                     "TRAITEMENT_RISQUE", body.priorite)
    audit(db, user.email, "CREATION", f"action:{a.code}", {"origine": f"risque:{r.code}"}, request)
    return {"code": a.code}


# ================================================================ Module 3 : contrôle interne
class ControleIn(BaseModel):
    code: str = Field(pattern=CODE)
    libelle: str = Field(min_length=5, max_length=240)
    processus_id: int
    risque_id: int | None = None
    nature: str = Field("PREVENTIF", pattern="^(PREVENTIF|DETECTIF)$")
    mode: str = Field("MANUEL", pattern="^(MANUEL|AUTOMATIQUE)$")
    frequence_jours: int = Field(90, ge=1, le=365)
    responsable: str = Field(min_length=2, max_length=120)


class ControleMaj(BaseModel):
    libelle: str | None = Field(None, min_length=5, max_length=240)
    frequence_jours: int | None = Field(None, ge=1, le=365)
    responsable: str | None = None


def ser_controle(c: Controle) -> dict:
    dernier = c.tests[-1] if c.tests else None
    prochain = (dernier.date_test if dernier else date.today()) + timedelta(days=c.frequence_jours)
    return {**to_dict(c), **proc_label(c.processus), "risque_code": c.risque.code if c.risque else None,
            "dernier_test": dernier.date_test.isoformat() if dernier else None,
            "dernier_resultat": dernier.resultat if dernier else None, "prochain_test": prochain.isoformat(),
            "en_retard": prochain < date.today(), "nb_tests": len(c.tests)}


crud(router, "/controles", Controle, "controles", ControleIn, ControleMaj, ser_controle, Controle.code)


class TestIn(BaseModel):
    date_test: date = Field(default_factory=date.today)
    resultat: str = Field(pattern="^(EFFICACE|PARTIELLEMENT_EFFICACE|INEFFICACE)$")
    commentaire: str = Field("", max_length=2000)


@router.post("/controles/{cid}/tests", status_code=201)
def tester(cid: int, body: TestIn, request: Request, db: Session = Depends(get_db),
           user: Utilisateur = Depends(require("controles", "CREER"))):
    c = db.get(Controle, cid)
    if not c:
        raise HTTPException(404, "Contrôle introuvable")
    if body.date_test > date.today():
        raise HTTPException(422, "La date du test ne peut pas être dans le futur")
    db.add(TestControle(controle_id=c.id, testeur=user.nom, **body.model_dump()))
    db.commit()
    if c.risque_id:
        recalculer_maitrise(db, c.risque_id)
    audit(db, user.email, "CREATION", f"test_controle:{c.code}", {"resultat": body.resultat}, request)
    return ser_controle(db.get(Controle, cid))


# ================================================================ Module 4 : audits
class AuditIn(BaseModel):
    reference: str = Field(pattern=r"^[A-Z0-9-]{3,20}$")
    titre: str = Field(min_length=5, max_length=200)
    type: str = Field(pattern="^(INTERNE|EXTERNE|QUALITE)$")
    processus_id: int | None = None
    auditeur: str = Field(min_length=2, max_length=160)
    date_debut: date
    date_fin: date
    perimetre: str = Field("", max_length=2000)


class AuditMaj(BaseModel):
    statut: str | None = Field(None, pattern="^(PLANIFIE|EN_COURS|RAPPORT|CLOTURE)$")
    date_fin: date | None = None
    perimetre: str | None = None


def ser_audit(a: Audit) -> dict:
    return {**to_dict(a), **proc_label(a.processus),
            "constats": [{**to_dict(c)} for c in a.constats],
            "nb_nc": sum(1 for c in a.constats if c.type.startswith("NC"))}


def _audit_dates(db, data):
    if data["date_fin"] < data["date_debut"]:
        raise HTTPException(422, "La date de fin précède la date de début")
    return data


crud(router, "/audits", Audit, "audits", AuditIn, AuditMaj, ser_audit, Audit.date_debut.desc(), avant_creation=_audit_dates)


class ConstatIn(BaseModel):
    type: str = Field(pattern="^(NC_MAJEURE|NC_MINEURE|OBSERVATION|POINT_FORT)$")
    description: str = Field(min_length=10, max_length=4000)
    exigence_id: int | None = None


@router.post("/audits/{aid}/constats", status_code=201)
def ajouter_constat(aid: int, body: ConstatIn, request: Request, db: Session = Depends(get_db),
                    user: Utilisateur = Depends(require("audits", "CREER"))):
    a = db.get(Audit, aid)
    if not a:
        raise HTTPException(404, "Audit introuvable")
    c = Constat(audit_id=a.id, **body.model_dump())
    db.add(c)
    db.commit()
    # Une non-conformité d'audit alimente le référentiel commun des événements (pas de double saisie)
    if body.type.startswith("NC") and a.processus_id:
        from ..services import nouvelle_reference_evenement
        db.add(Evenement(reference=nouvelle_reference_evenement(db), type="NON_CONFORMITE", origine="AUDIT",
                         texte=f"[{a.reference}] {body.description}", processus_id=a.processus_id,
                         gravite="MAJEURE" if body.type == "NC_MAJEURE" else "MINEURE", statut="EN_TRAITEMENT",
                         declarant=user.nom))
        db.commit()
    audit(db, user.email, "CREATION", f"constat:{a.reference}:{c.id}", {"type": body.type}, request)
    return to_dict(c)


@router.post("/constats/{cid}/recommandation", status_code=201)
def recommandation(cid: int, body: ActionOrigineIn, request: Request, db: Session = Depends(get_db),
                   user: Utilisateur = Depends(require("audits", "CREER"))):
    c = db.get(Constat, cid)
    if not c:
        raise HTTPException(404, "Constat introuvable")
    a = creer_action(db, "CONSTAT", c.id, body.libelle, c.audit.processus_id or 1, body.responsable, body.echeance,
                     "RECOMMANDATION" if c.audit.type != "QUALITE" else "CORRECTIVE", body.priorite)
    audit(db, user.email, "CREATION", f"action:{a.code}", {"origine": f"constat:{c.id}"}, request)
    return {"code": a.code}


# ================================================================ Module 5 : comité d'audit et organes de gouvernance
@router.get("/instances")
def instances(db: Session = Depends(get_db), _: Utilisateur = Depends(require("gouvernance"))):
    return [to_dict(i) for i in db.query(Instance).order_by(Instance.id)]


class ReunionIn(BaseModel):
    instance_id: int
    date_reunion: date
    ordre_du_jour: str = Field(min_length=5, max_length=4000)


class ReunionMaj(BaseModel):
    statut: str | None = Field(None, pattern="^(PLANIFIEE|TENUE|PV_VALIDE)$")
    compte_rendu: str | None = Field(None, max_length=20000)
    ordre_du_jour: str | None = None


def ser_reunion(r: Reunion) -> dict:
    return {**to_dict(r), "instance": r.instance.nom, "instance_type": r.instance.type,
            "decisions": [to_dict(d) for d in r.decisions]}


crud(router, "/reunions", Reunion, "gouvernance", ReunionIn, ReunionMaj, ser_reunion, Reunion.date_reunion.desc())


class DecisionIn(BaseModel):
    libelle: str = Field(min_length=5, max_length=2000)
    action: ActionOrigineIn | None = None
    processus_id: int | None = None


@router.post("/reunions/{rid}/decisions", status_code=201)
def decider(rid: int, body: DecisionIn, request: Request, db: Session = Depends(get_db),
            user: Utilisateur = Depends(require("gouvernance", "CREER"))):
    r = db.get(Reunion, rid)
    if not r:
        raise HTTPException(404, "Réunion introuvable")
    if r.statut == "PV_VALIDE":
        raise HTTPException(409, "PV validé : la réunion est verrouillée")
    d = Decision(reunion_id=r.id, libelle=body.libelle)
    db.add(d)
    db.commit()
    code = None
    if body.action:
        a = creer_action(db, "DECISION", d.id, body.action.libelle, body.processus_id or 1, body.action.responsable,
                         body.action.echeance, "AMELIORATION", body.action.priorite)
        code = a.code
    audit(db, user.email, "CREATION", f"decision:{d.id}", {"reunion": rid, "action": code}, request)
    return {**to_dict(d), "action": code}


# ================================================================ Module 6 : conformité
class ExigenceIn(BaseModel):
    referentiel: str = Field(min_length=3, max_length=60)
    reference: str = Field(min_length=1, max_length=40)
    libelle: str = Field(min_length=5, max_length=4000)
    processus_id: int | None = None


class ExigenceMaj(BaseModel):
    libelle: str | None = None
    processus_id: int | None = None


def ser_exigence(e: Exigence) -> dict:
    return {**to_dict(e), **proc_label(e.processus)}


crud(router, "/exigences", Exigence, "conformite", ExigenceIn, ExigenceMaj, ser_exigence,
     (Exigence.referentiel, Exigence.id))


class EvaluationIn(BaseModel):
    statut: str = Field(pattern="^(CONFORME|PARTIEL|NON_CONFORME)$")
    preuve: str = Field(min_length=5, max_length=4000)
    ecart: ActionOrigineIn | None = None


@router.post("/exigences/{eid}/evaluer")
def evaluer(eid: int, body: EvaluationIn, request: Request, db: Session = Depends(get_db),
            user: Utilisateur = Depends(require("conformite", "VALIDER"))):
    e = db.get(Exigence, eid)
    if not e:
        raise HTTPException(404, "Exigence introuvable")
    if body.statut != "CONFORME" and not body.ecart:
        raise HTTPException(422, "Un écart de conformité exige une action de mise en conformité")
    e.statut, e.preuve, e.date_evaluation = body.statut, body.preuve, date.today()
    db.commit()
    code = None
    if body.ecart:
        a = creer_action(db, "EXIGENCE", e.id, body.ecart.libelle, e.processus_id or 1, body.ecart.responsable,
                         body.ecart.echeance, "CORRECTIVE", body.ecart.priorite)
        code = a.code
    audit(db, user.email, "VALIDATION", f"exigence:{e.referentiel}:{e.reference}", {"statut": body.statut, "action": code}, request)
    return {**ser_exigence(e), "action": code}


@router.get("/conformite/synthese")
def synthese_conformite(db: Session = Depends(get_db), _: Utilisateur = Depends(require("conformite"))):
    out = {}
    for e in db.query(Exigence):
        s = out.setdefault(e.referentiel, {"referentiel": e.referentiel, "CONFORME": 0, "PARTIEL": 0, "NON_CONFORME": 0, "NON_EVALUE": 0})
        s[e.statut] += 1
    for s in out.values():
        evalue = s["CONFORME"] + s["PARTIEL"] + s["NON_CONFORME"]
        s["taux"] = round((s["CONFORME"] + 0.5 * s["PARTIEL"]) / evalue, 3) if evalue else None
    return sorted(out.values(), key=lambda s: s["referentiel"])
