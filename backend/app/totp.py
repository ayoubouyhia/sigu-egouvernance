"""Outil de démonstration : affiche le code MFA courant d'un compte administrateur.
Usage : python -m app.totp admin@crism.ma   (en production, le code vient de l'application d'authentification)"""
import sys

from .auth import code_totp
from .database import SessionLocal
from .models import Utilisateur

if __name__ == "__main__":
    u = SessionLocal().query(Utilisateur).filter_by(email=sys.argv[1]).first()
    print(code_totp(u.mfa_secret) if u and u.mfa_secret else "Compte sans secret MFA")
