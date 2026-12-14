"""Règles de calcul des indicateurs (atteinte de la cible, statut, tendance)."""
from .models import Indicateur


def atteinte(k: Indicateur, valeur: float) -> float:
    if k.sens == "hausse":
        return valeur / k.cible if k.cible else 0
    return k.cible / valeur if valeur else 0


def statut(k: Indicateur, valeur: float) -> str:
    a = atteinte(k, valeur)
    return "VERT" if a >= 1 else "ORANGE" if a >= 1 - k.tolerance else "ROUGE"


def resume_indicateur(k: Indicateur) -> dict:
    mesures = k.mesures
    der = mesures[-1] if mesures else None
    prec = mesures[-13] if len(mesures) >= 13 else None
    return {
        "id": k.id, "code": k.code, "nom": k.nom, "unite": k.unite, "volet": k.volet, "objectif_qualite": k.objectif_qualite,
        "processus_code": k.processus.code, "processus_nom": k.processus.nom, "cible": k.cible, "sens": k.sens,
        "valeur": der.valeur if der else None, "periode": der.periode.isoformat() if der else None,
        "variation_annuelle": round(der.valeur - prec.valeur, 2) if der and prec else None,
        "atteinte": round(atteinte(k, der.valeur), 3) if der else None,
        "statut": statut(k, der.valeur) if der else "GRIS",
        "tendance": [m.valeur for m in mesures[-12:]],
    }
