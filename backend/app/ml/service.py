"""Services d'inférence : chargés une fois au démarrage, utilisés par l'API."""
import json
import warnings
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

from ..config import ARTIFACTS_DIR
from .data_gen import detecter_gravite

LIBELLES_FACTEURS = {
    "type_action": "Type d'action",
    "origine": "Origine de l'action",
    "priorite": "Priorité",
    "duree_prevue_jours": "Durée prévue",
    "charge_responsable": "Charge du responsable (actions ouvertes)",
    "nb_relances": "Relances déjà envoyées",
    "ecart_temps_avancement": "Avancement en retard sur le temps écoulé",
}


@lru_cache
def _classifieur():
    return joblib.load(ARTIFACTS_DIR / "classifieur_evenements.joblib")


@lru_cache
def _retard():
    return joblib.load(ARTIFACTS_DIR / "modele_retard_actions.joblib")


def registre() -> list[dict]:
    path = ARTIFACTS_DIR / "registre_modeles.json"
    return json.loads(path.read_text()) if path.exists() else []


def version_modele(nom: str) -> str | None:
    return next((m["version"] for m in registre() if m["nom"] == nom), None)


def modeles_disponibles() -> bool:
    return (ARTIFACTS_DIR / "classifieur_evenements.joblib").exists() and (ARTIFACTS_DIR / "modele_retard_actions.joblib").exists()


def recharger():
    _classifieur.cache_clear()
    _retard.cache_clear()


# --- Affectation des événements (incidents, réclamations) au processus concerné ------
def classer_evenement(texte: str) -> dict:
    pipe = _classifieur()
    proba = pipe.predict_proba([texte])[0]
    ordre = np.argsort(proba)[::-1]
    classes = pipe.classes_
    top = [{"processus": classes[i], "proba": round(float(proba[i]), 3)} for i in ordre[:3]]
    return {"processus": top[0]["processus"], "confiance": top[0]["proba"], "top3": top, "gravite": detecter_gravite(texte)}


# --- Risque de retard des actions ---------------------------------------------------
def features_action(a, charge: int, aujourd_hui) -> dict:
    duree = max(1, (a.echeance - a.date_creation).days)
    ecoule = min(1.5, max(0.0, (aujourd_hui - a.date_creation).days / duree))
    return {"type_action": a.type, "origine": a.origine_type, "priorite": a.priorite, "duree_prevue_jours": duree,
            "charge_responsable": charge, "nb_relances": a.nb_relances, "ecart_temps_avancement": ecoule - a.avancement}


def risque_retard(features: dict) -> dict:
    """Probabilité de retard + explication locale par ablation (remplacement par la valeur médiane)."""
    art = _retard()
    pipe, medianes = art["pipeline"], art["medianes"]
    X = pd.DataFrame([features])
    p = float(pipe.predict_proba(X)[0, 1])
    contributions = []
    for col, med in medianes.items():
        X2 = X.copy()
        X2[col] = med
        delta = p - float(pipe.predict_proba(X2)[0, 1])
        if abs(delta) >= 0.01:
            v = features[col]
            contributions.append({"facteur": LIBELLES_FACTEURS[col], "variable": col,
                                  "valeur": v if isinstance(v, str) else round(float(v), 2), "impact": round(delta, 3)})
    contributions.sort(key=lambda c: abs(c["impact"]), reverse=True)
    return {"probabilite": round(p, 3), "facteurs": contributions[:4]}


# --- Séries temporelles des KPI -------------------------------------------------------
def _serie(dates, valeurs) -> pd.Series:
    return pd.Series(valeurs, index=pd.DatetimeIndex(dates)).asfreq("MS")


def prevoir(dates, valeurs, horizon: int = 6) -> dict:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    s = _serie(dates, valeurs).interpolate()
    saisonnier = len(s) >= 24

    def fit(serie):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ExponentialSmoothing(serie, trend="add", damped_trend=True,
                                        seasonal="add" if saisonnier else None,
                                        seasonal_periods=12 if saisonnier else None).fit()

    # backtest : on cache les 6 derniers mois et on compare au modèle naïf saisonnier
    mape = mape_naif = None
    if len(s) >= 30:
        train, test = s[:-6], s[-6:]
        pred_bt = fit(train).forecast(6)
        naif = s[-18:-12].values
        mape = float(np.mean(np.abs((test.values - pred_bt.values) / test.values)) * 100)
        mape_naif = float(np.mean(np.abs((test.values - naif) / test.values)) * 100)

    modele = fit(s)
    fc = modele.forecast(horizon)
    sigma = float(np.std(modele.resid.dropna()))
    pas = np.sqrt(np.arange(1, horizon + 1))
    return {
        "methode": "Holt-Winters" + (" saisonnier" if saisonnier else ""),
        "mape_backtest": round(mape, 2) if mape is not None else None,
        "mape_naif_saisonnier": round(mape_naif, 2) if mape_naif is not None else None,
        "points": [
            {"periode": d.date().isoformat(), "prevision": round(float(v), 2),
             "bas80": round(float(v - 1.28 * sigma * k), 2), "haut80": round(float(v + 1.28 * sigma * k), 2),
             "bas95": round(float(v - 1.96 * sigma * k), 2), "haut95": round(float(v + 1.96 * sigma * k), 2)}
            for d, v, k in zip(fc.index, fc.values, pas)
        ],
    }


def detecter_anomalies(dates, valeurs, seuil: float = 3.5) -> list[dict]:
    """Régression robuste (Huber) tendance + saisonnalité de Fourier, puis z-score robuste (MAD) des résidus.

    Plus stable que STL sur des séries courtes (36 mois) : STL ajuste alors parfaitement chaque mois
    et les résidus s'annulent. La régression de Huber n'est pas « tirée » par les anomalies elles-mêmes.
    """
    from sklearn.linear_model import HuberRegressor

    s = _serie(dates, valeurs).interpolate()
    if len(s) < 24:
        return []
    t = np.arange(len(s))
    mois = s.index.month.values
    X = np.column_stack([t / len(s)] + [f(2 * np.pi * k * mois / 12) for k in (1, 2) for f in (np.sin, np.cos)])
    modele = HuberRegressor(epsilon=1.35, max_iter=500).fit(X, s.values)
    attendu = modele.predict(X)
    resid = s.values - attendu
    mad = float(np.median(np.abs(resid - np.median(resid))))
    mad = max(mad, 1e-3 * (np.median(np.abs(s.values)) or 1))
    z = 0.6745 * (resid - np.median(resid)) / mad
    out = []
    for i in np.where(np.abs(z) > seuil)[0]:
        sens = "au-dessus" if z[i] > 0 else "en dessous"
        out.append({"periode": s.index[i].date(), "valeur": float(s.iloc[i]), "attendu": round(float(attendu[i]), 2),
                    "score": round(float(abs(z[i])), 2),
                    "explication": f"Valeur {sens} du niveau attendu ({attendu[i]:.1f}) compte tenu de la tendance "
                                   f"et de la saisonnalité ; écart de {abs(z[i]):.1f} écarts robustes."})
    return out
