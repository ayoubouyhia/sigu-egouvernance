"""Authentification (JWT + MFA TOTP pour les administrateurs), verrouillage anti-force brute,
droits par profil et par action (CPS exigences 10 et 24), journalisation (exigences 14 et 26)."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import JWT_ALGO, JWT_EXPIRE_MINUTES, SECRET_KEY
from .database import get_db
from .models import AuditLog, Utilisateur

bearer = HTTPBearer(auto_error=False)

MODULES = {
    "processus": "Cartographie des processus et procédures",
    "risques": "Gestion des risques",
    "controles": "Contrôle interne",
    "audits": "Gestion des audits",
    "gouvernance": "Comité d'audit et organes de gouvernance",
    "conformite": "Gestion de la conformité",
    "evenements": "Incidents, réclamations et non-conformités",
    "actions": "Recommandations et plans d'action",
    "qualite": "Système de management de la qualité",
    "indicateurs": "Indicateurs et tableaux de bord",
    "administration": "Administration et fonctions transversales",
}
ACTIONS = ["CONSULTER", "CREER", "MODIFIER", "VALIDER", "PUBLIER", "SUPPRIMER"]
MAX_ECHECS, VERROU_MINUTES = 5, 15


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    return bcrypt.checkpw(pw.encode(), hashed.encode())


# ---------------------------------------------------------------- TOTP (RFC 6238), sans dépendance externe
def nouveau_secret_totp() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_totp(secret: str, t: float | None = None, pas: int = 30) -> str:
    cle = base64.b32decode(secret + "=" * (-len(secret) % 8))
    compteur = int((t or time.time()) // pas)
    h = hmac.new(cle, struct.pack(">Q", compteur), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def verifier_totp(secret: str, code: str) -> bool:
    now = time.time()
    return any(hmac.compare_digest(code_totp(secret, now + d * 30), code.strip()) for d in (-1, 0, 1))


def uri_totp(secret: str, email: str) -> str:
    return f"otpauth://totp/SIGU%20CRI%20SM:{email}?secret={secret}&issuer=SIGU%20CRI%20SM"


# ---------------------------------------------------------------- Jetons
def create_token(user: Utilisateur, mfa_ok: bool) -> str:
    payload = {"sub": user.email, "profil": user.profil.nom, "mfa": mfa_ok,
               "exp": datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)}
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGO)


def create_mfa_challenge(user: Utilisateur) -> str:
    payload = {"sub": user.email, "etape": "mfa", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGO)


def lire_challenge(token: str) -> str:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGO])
    except jwt.PyJWTError:
        raise HTTPException(401, "Étape MFA expirée, reconnectez-vous")
    if payload.get("etape") != "mfa":
        raise HTTPException(401, "Jeton MFA invalide")
    return payload["sub"]


def est_administrateur(user: Utilisateur) -> bool:
    return "SUPPRIMER" in user.profil.permissions.get("administration", [])


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Utilisateur:
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise")
    try:
        payload = jwt.decode(cred.credentials, SECRET_KEY, algorithms=[JWT_ALGO])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou expiré")
    if payload.get("etape") == "mfa":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Second facteur requis")
    user = db.query(Utilisateur).filter_by(email=payload.get("sub")).first()
    if not user or not user.actif:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Compte inconnu ou désactivé")
    if est_administrateur(user) and not payload.get("mfa"):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "MFA obligatoire pour les comptes administrateurs")
    return user


def peut(user: Utilisateur, module: str, action: str) -> bool:
    return action in (user.profil.permissions or {}).get(module, [])


def require(module: str, action: str = "CONSULTER"):
    def checker(user: Utilisateur = Depends(current_user)) -> Utilisateur:
        if not peut(user, module, action):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Droit requis : {action} sur « {MODULES[module]} »")
        return user
    return checker


def ip_client(request: Request | None) -> str | None:
    if request is None:
        return None
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else None)


def audit(db: Session, acteur: str, action: str, objet: str, details: dict | None = None, request: Request | None = None):
    db.add(AuditLog(acteur=acteur, action=action, objet=objet, details=details, ip=ip_client(request)))
    db.commit()
