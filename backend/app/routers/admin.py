"""Module 11 : administration et fonctions transversales (utilisateurs, profils et droits, notifications,
historiques, export/import, échange avec le système d'archivage électronique)."""
import csv
import io
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import ACTIONS, MODULES, audit, current_user, hash_password, require
from ..crud import to_dict
from ..database import get_db
from ..models import (
    Action,
    AuditLog,
    Controle,
    Evenement,
    Exigence,
    Notification,
    Procedure,
    Processus,
    Profil,
    Risque,
    Utilisateur,
    maintenant,
)

router = APIRouter(tags=["Administration et fonctions transversales"])


def ser_user(u: Utilisateur) -> dict:
    return {"id": u.id, "email": u.email, "nom": u.nom, "fonction": u.fonction, "profil": u.profil.nom, "profil_id": u.profil_id,
            "entite": u.entite.nom if u.entite else None, "actif": u.actif, "mfa_actif": u.mfa_actif,
            "verrouille": bool(u.verrouille_jusqu and u.verrouille_jusqu > maintenant())}


@router.get("/utilisateurs")
def utilisateurs(db: Session = Depends(get_db), _: Utilisateur = Depends(require("administration"))):
    return [ser_user(u) for u in db.query(Utilisateur).order_by(Utilisateur.nom)]


class UtilisateurIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", max_length=120)
    nom: str = Field(min_length=3, max_length=120)
    fonction: str = Field("", max_length=160)
    profil_id: int
    mot_de_passe: str = Field(min_length=12, max_length=128, description="12 caractères minimum")


@router.post("/utilisateurs", status_code=201)
def creer_utilisateur(body: UtilisateurIn, request: Request, db: Session = Depends(get_db),
                      user: Utilisateur = Depends(require("administration", "CREER"))):
    pw = body.mot_de_passe
    if not (any(c.isdigit() for c in pw) and any(c.isupper() for c in pw) and any(not c.isalnum() for c in pw)):
        raise HTTPException(422, "Mot de passe : au moins une majuscule, un chiffre et un caractère spécial")
    if db.query(Utilisateur).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "Doublon : un compte existe déjà avec cette adresse")
    u = Utilisateur(email=body.email.lower(), nom=body.nom, fonction=body.fonction, profil_id=body.profil_id,
                    hashed_password=hash_password(pw))
    db.add(u)
    db.commit()
    audit(db, user.email, "CREATION", f"utilisateur:{u.email}", {"profil_id": u.profil_id}, request)
    return ser_user(u)


class UtilisateurMaj(BaseModel):
    profil_id: int | None = None
    actif: bool | None = None
    deverrouiller: bool | None = None


@router.patch("/utilisateurs/{uid}")
def maj_utilisateur(uid: int, body: UtilisateurMaj, request: Request, db: Session = Depends(get_db),
                    user: Utilisateur = Depends(require("administration", "MODIFIER"))):
    u = db.get(Utilisateur, uid)
    if not u:
        raise HTTPException(404, "Utilisateur introuvable")
    if u.id == user.id and body.actif is False:
        raise HTTPException(409, "Vous ne pouvez pas désactiver votre propre compte")
    if body.profil_id:
        u.profil_id = body.profil_id
    if body.actif is not None:
        u.actif = body.actif
    if body.deverrouiller:
        u.echecs_connexion, u.verrouille_jusqu = 0, None
    db.commit()
    audit(db, user.email, "MODIFICATION", f"utilisateur:{u.email}", body.model_dump(exclude_none=True), request)
    return ser_user(db.get(Utilisateur, uid))


@router.get("/profils")
def profils(db: Session = Depends(get_db), _: Utilisateur = Depends(require("administration"))):
    return {"modules": MODULES, "actions": ACTIONS,
            "profils": [{**to_dict(p), "utilisateurs": db.query(Utilisateur).filter_by(profil_id=p.id).count()}
                        for p in db.query(Profil).order_by(Profil.id)]}


class DroitsIn(BaseModel):
    permissions: dict[str, list[str]]


@router.put("/profils/{pid}/droits")
def modifier_droits(pid: int, body: DroitsIn, request: Request, db: Session = Depends(get_db),
                    user: Utilisateur = Depends(require("administration", "MODIFIER"))):
    p = db.get(Profil, pid)
    if not p:
        raise HTTPException(404, "Profil introuvable")
    for module, acts in body.permissions.items():
        if module not in MODULES or any(a not in ACTIONS for a in acts):
            raise HTTPException(422, f"Droit inconnu dans « {module} »")
    if p.id == user.profil_id and "MODIFIER" not in body.permissions.get("administration", []):
        raise HTTPException(409, "Vous ne pouvez pas retirer à votre propre profil le droit d'administrer")
    avant = p.permissions
    p.permissions = body.permissions
    db.commit()
    audit(db, user.email, "MODIFICATION", f"profil:{p.nom}", {"avant": avant, "apres": body.permissions}, request)
    return to_dict(p)


@router.get("/notifications")
def notifications(tout: bool = False, db: Session = Depends(get_db), user: Utilisateur = Depends(current_user)):
    q = db.query(Notification)
    if not (tout and "CONSULTER" in user.profil.permissions.get("administration", [])):
        q = q.filter(Notification.destinataire == user.nom)
    return [to_dict(n) for n in q.order_by(Notification.date_creation.desc()).limit(200)]


@router.post("/notifications/{nid}/lue")
def marquer_lue(nid: int, db: Session = Depends(get_db), user: Utilisateur = Depends(current_user)):
    n = db.get(Notification, nid)
    if not n or n.destinataire != user.nom:
        raise HTTPException(404, "Notification introuvable")
    n.lue = True
    db.commit()
    return {"ok": True}


@router.get("/journal")
def journal(acteur: str | None = None, action: str | None = None, limit: int = 200, db: Session = Depends(get_db),
            _: Utilisateur = Depends(require("administration"))):
    q = db.query(AuditLog)
    if acteur:
        q = q.filter(AuditLog.acteur == acteur)
    if action:
        q = q.filter(AuditLog.action == action)
    return [{**to_dict(e)} for e in q.order_by(AuditLog.ts.desc()).limit(min(limit, 1000))]


@router.post("/journal/purge")
def purger_journal(request: Request, db: Session = Depends(get_db), user: Utilisateur = Depends(require("administration", "SUPPRIMER"))):
    """Rétention : seules les entrées de plus de 13 mois sont purgées (exigence 26 : 12 mois minimum)."""
    limite = maintenant() - timedelta(days=396)
    n = db.query(AuditLog).filter(AuditLog.ts < limite).delete()
    db.commit()
    audit(db, user.email, "SUPPRESSION", "journal:purge", {"avant": limite.isoformat(), "entrees": n}, request)
    return {"purgees": n, "conservation_jusqu_au": limite.date().isoformat()}


EXPORTS = {"risques": (Risque, "risques"), "controles": (Controle, "controles"), "actions": (Action, "actions"),
           "evenements": (Evenement, "evenements"), "exigences": (Exigence, "conformite"),
           "procedures": (Procedure, "processus"), "processus": (Processus, "processus")}


@router.get("/export/{objet}.csv")
def exporter(objet: str, request: Request, db: Session = Depends(get_db), user: Utilisateur = Depends(current_user)):
    if objet not in EXPORTS:
        raise HTTPException(404, "Export inconnu")
    model, module = EXPORTS[objet]
    if "CONSULTER" not in user.profil.permissions.get(module, []):
        raise HTTPException(403, "Droit de consultation requis")
    rows = [to_dict(o) for o in db.query(model)]
    buf = io.StringIO()
    buf.write("﻿")  # BOM : ouverture correcte des accents dans Excel
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0]), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    audit(db, user.email, "EXPORT", f"{objet}.csv", {"lignes": len(rows)}, request)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f"attachment; filename=sigu_{objet}_{date.today()}.csv"})


@router.post("/import/exigences")
async def importer_exigences(fichier: UploadFile, request: Request, db: Session = Depends(get_db),
                             user: Utilisateur = Depends(require("conformite", "CREER"))):
    """Import du référentiel juridique (CSV ; colonnes : referentiel;reference;libelle). Les doublons sont ignorés."""
    contenu = (await fichier.read(2_000_000)).decode("utf-8-sig")
    lecteur = csv.DictReader(io.StringIO(contenu), delimiter=";")
    if not lecteur.fieldnames or not {"referentiel", "reference", "libelle"} <= set(lecteur.fieldnames):
        raise HTTPException(422, "Colonnes attendues : referentiel;reference;libelle")
    ajoutees, ignorees, erreurs = 0, 0, []
    for i, ligne in enumerate(lecteur, start=2):
        ref, art, lib = (ligne.get(k, "").strip() for k in ("referentiel", "reference", "libelle"))
        if not (ref and art and len(lib) >= 5):
            erreurs.append(f"ligne {i} incomplète")
            continue
        if db.query(Exigence).filter_by(referentiel=ref, reference=art).first():
            ignorees += 1
            continue
        db.add(Exigence(referentiel=ref, reference=art, libelle=lib))
        ajoutees += 1
    db.commit()
    audit(db, user.email, "IMPORT", "exigences", {"ajoutees": ajoutees, "doublons": ignorees, "erreurs": len(erreurs)}, request)
    return {"ajoutees": ajoutees, "doublons_ignores": ignorees, "erreurs": erreurs[:20]}


@router.get("/archivage/manifeste")
def manifeste_archivage(request: Request, db: Session = Depends(get_db), user: Utilisateur = Depends(require("processus"))):
    """Échange avec le système d'archivage électronique (SAE) : manifeste des documents publiés et archivés,
    au format pivot JSON que le connecteur du SAE consomme (CPS exigences 02 et 17)."""
    docs = db.query(Procedure).filter(Procedure.statut.in_(["PUBLIEE", "ARCHIVEE"])).all()
    audit(db, user.email, "EXPORT", "archivage:manifeste", {"documents": len(docs)}, request)
    return {"producteur": "SIGU – CRI Souss-Massa", "date": date.today().isoformat(), "documents": [
        {"identifiant": f"{d.reference}-v{d.version}", "titre": d.titre, "type": d.type_document, "statut": d.statut,
         "processus": d.processus.code, "date_publication": d.date_publication.isoformat() if d.date_publication else None,
         "approbateur": d.approbateur, "format_attendu": "PDF/A-2b", "duree_conservation_ans": 10} for d in docs]}
