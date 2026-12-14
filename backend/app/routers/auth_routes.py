"""Connexion en deux étapes pour les administrateurs (MFA TOTP), verrouillage après 5 échecs."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import (
    MAX_ECHECS,
    VERROU_MINUTES,
    audit,
    create_mfa_challenge,
    create_token,
    current_user,
    est_administrateur,
    lire_challenge,
    nouveau_secret_totp,
    uri_totp,
    verifier_totp,
    verify_password,
)
from ..database import get_db
from ..models import Utilisateur, maintenant

router = APIRouter(prefix="/auth", tags=["Authentification"])


class LoginIn(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=128)


def profil(u: Utilisateur) -> dict:
    return {"email": u.email, "nom": u.nom, "fonction": u.fonction, "profil": u.profil.nom, "permissions": u.profil.permissions,
            "mfa_actif": u.mfa_actif}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.query(Utilisateur).filter_by(email=body.email.lower().strip()).first()
    generic = HTTPException(401, "Identifiants incorrects")  # message identique : pas d'énumération des comptes
    if not user or not user.actif:
        raise generic
    if user.verrouille_jusqu and user.verrouille_jusqu > maintenant():
        raise HTTPException(423, "Compte temporairement verrouillé après plusieurs échecs. Réessayez plus tard.")
    if not verify_password(body.password, user.hashed_password):
        user.echecs_connexion += 1
        if user.echecs_connexion >= MAX_ECHECS:
            user.verrouille_jusqu = maintenant() + timedelta(minutes=VERROU_MINUTES)
            user.echecs_connexion = 0
        db.commit()
        audit(db, user.email, "ECHEC_CONNEXION", "session", request=request)
        raise generic
    user.echecs_connexion = 0
    db.commit()
    if est_administrateur(user):
        if not user.mfa_secret:
            user.mfa_secret = nouveau_secret_totp()
            db.commit()
        reponse = {"mfa_requis": True, "challenge": create_mfa_challenge(user)}
        if not user.mfa_actif:  # premier enrôlement : le secret est montré une seule fois
            reponse["enrolement"] = {"secret": user.mfa_secret, "uri": uri_totp(user.mfa_secret, user.email)}
        return reponse
    audit(db, user.email, "CONNEXION", "session", request=request)
    return {"access_token": create_token(user, mfa_ok=False), "token_type": "bearer", "utilisateur": profil(user)}


class MfaIn(BaseModel):
    challenge: str
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/mfa")
def mfa(body: MfaIn, request: Request, db: Session = Depends(get_db)):
    user = db.query(Utilisateur).filter_by(email=lire_challenge(body.challenge)).first()
    if not user or not user.mfa_secret or not verifier_totp(user.mfa_secret, body.code):
        if user:
            audit(db, user.email, "ECHEC_MFA", "session", request=request)
        raise HTTPException(401, "Code de vérification incorrect")
    user.mfa_actif = True
    db.commit()
    audit(db, user.email, "CONNEXION", "session", {"mfa": True}, request)
    return {"access_token": create_token(user, mfa_ok=True), "token_type": "bearer", "utilisateur": profil(user)}


@router.get("/me")
def me(user: Utilisateur = Depends(current_user)):
    return profil(user)
