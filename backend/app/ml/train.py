"""Entraînement des modèles supervisés + registre des modèles (gouvernance de l'IA).

Usage : python -m app.ml.train
Si MLFLOW_TRACKING_URI est défini et mlflow installé, les runs sont aussi tracés dans MLflow.
"""
import json
import os
from datetime import datetime, timezone

import joblib
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import OneHotEncoder

from ..config import ARTIFACTS_DIR
from .data_gen import generer_evenements, generer_historique_actions

FEATURES_ACTION = ["type_action", "origine", "priorite", "duree_prevue_jours", "charge_responsable", "nb_relances",
                   "ecart_temps_avancement"]
CATEGORIELLES = ["type_action", "origine", "priorite"]


def _version() -> str:
    return datetime.now(timezone.utc).strftime("v%Y%m%d.%H%M")


def _mlflow_log(nom: str, params: dict, metrics: dict, model):
    uri = os.getenv("MLFLOW_TRACKING_URI")
    if not uri:
        return
    try:
        import mlflow
        import mlflow.sklearn
    except ImportError:
        print("mlflow non installé : traçage MLflow ignoré")
        return
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("sigu-grc-smq")
    with mlflow.start_run(run_name=nom):
        mlflow.log_params(params)
        mlflow.log_metrics({k: v for k, v in metrics.items() if isinstance(v, (int, float))})
        mlflow.sklearn.log_model(model, nom, registered_model_name=nom)


def _pipeline_texte():
    features = FeatureUnion([
        ("mots", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
        ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
    ])
    return Pipeline([("features", features), ("clf", LogisticRegression(max_iter=2000, C=5))])


def entrainer_classifieur_evenements():
    df = generer_evenements()
    # Évaluation honnête : aucune formulation du test n'est vue à l'entraînement (découpage par groupe)
    idx_tr, idx_te = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=1).split(df, groups=df.formulation))
    tr, te = df.iloc[idx_tr], df.iloc[idx_te]
    pred = _pipeline_texte().fit(tr.texte, tr.categorie).predict(te.texte)
    metrics = {"accuracy": round(float(accuracy_score(te.categorie, pred)), 4),
               "f1_macro": round(float(f1_score(te.categorie, pred, average="macro")), 4)}
    par_langue = {}
    for lang in ("fr", "ar", "da"):
        m = (te.langue == lang).values
        par_langue[lang] = round(float(f1_score(te.categorie[m], pred[m], average="macro")), 4)
    print("Classifieur des événements :", {**metrics, "f1_par_langue": par_langue})
    ref_dist = df.categorie.value_counts(normalize=True).round(4).to_dict()
    pipe = _pipeline_texte().fit(df.texte, df.categorie)  # modèle final sur toutes les données
    joblib.dump(pipe, ARTIFACTS_DIR / "classifieur_evenements.joblib")
    _mlflow_log("classifieur_evenements", {"C": 5, "ngram_chars": "2-5"}, metrics, pipe)
    return {**metrics, "f1_par_langue": par_langue}, len(df), ref_dist


def entrainer_modele_retard_actions():
    df = generer_historique_actions()
    X, y = df[FEATURES_ACTION], df.retard
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, random_state=0, stratify=y)
    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORIELLES)], remainder="passthrough")
    pipe = Pipeline([("pre", pre), ("gb", GradientBoostingClassifier(n_estimators=200, max_depth=3, learning_rate=0.05,
                                                                      random_state=0))])
    pipe.fit(X_tr, y_tr)
    proba = pipe.predict_proba(X_te)[:, 1]
    pred = (proba >= 0.5).astype(int)
    metrics = {"roc_auc": round(float(roc_auc_score(y_te, proba)), 4), "f1": round(float(f1_score(y_te, pred)), 4),
               "accuracy": round(float(accuracy_score(y_te, pred)), 4), "taux_retard_historique": round(float(y.mean()), 4)}
    print("Modèle de retard des actions :", metrics)
    medianes = {c: (X[c].mode()[0] if c in CATEGORIELLES else float(X[c].median())) for c in FEATURES_ACTION}
    joblib.dump({"pipeline": pipe, "medianes": medianes}, ARTIFACTS_DIR / "modele_retard_actions.joblib")
    _mlflow_log("modele_retard_actions", {"n_estimators": 200, "max_depth": 3}, metrics, pipe)
    return metrics, len(df)


def main():
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    version = _version()
    now = datetime.now(timezone.utc).isoformat()
    m_cls, n_cls, ref_dist = entrainer_classifieur_evenements()
    m_ret, n_ret = entrainer_modele_retard_actions()
    registre = [
        {"nom": "classifieur_evenements", "version": version, "date_entrainement": now,
         "algorithme": "TF-IDF (mots + caractères) + régression logistique",
         "usage": "Affecter chaque incident ou réclamation au processus concerné (module 7)",
         "donnees": f"{n_cls} événements synthétiques FR/AR/darija (test sur formulations inédites)", "metriques": m_cls,
         "niveau_risque": "Limité", "proprietaire": "Responsable qualité et risques",
         "supervision_humaine": "Qualification par un agent si confiance < seuil", "distribution_reference": ref_dist},
        {"nom": "modele_retard_actions", "version": version, "date_entrainement": now,
         "algorithme": "Gradient Boosting (scikit-learn)",
         "usage": "Probabilité qu'une action corrective ou recommandation soit clôturée avec plus de 30 jours de retard (module 8)",
         "donnees": f"{n_ret} actions historiques synthétiques", "metriques": m_ret,
         "niveau_risque": "Limité", "proprietaire": "Cellule audit interne",
         "supervision_humaine": "Aide au suivi et aux relances, aucune décision automatique"},
        {"nom": "prevision_indicateurs", "version": "statsmodels-0.14", "date_entrainement": "à la volée",
         "algorithme": "Holt-Winters (tendance amortie + saisonnalité 12 mois)",
         "usage": "Prévision à 6 mois des indicateurs et objectifs qualité (modules 9-10)",
         "donnees": "Historique mensuel de chaque indicateur", "metriques": {"evaluation": "backtest MAPE par indicateur"},
         "niveau_risque": "Minimal", "proprietaire": "Responsable qualité", "supervision_humaine": "Indicatif"},
        {"nom": "detection_anomalies", "version": "huber-mad-1.0", "date_entrainement": "à la volée",
         "algorithme": "Régression de Huber (tendance + Fourier) + z-score robuste (MAD)",
         "usage": "Signaler les valeurs atypiques des indicateurs", "donnees": "Historique mensuel de chaque indicateur",
         "metriques": {"seuil_z": 3.5}, "niveau_risque": "Minimal", "proprietaire": "Responsable qualité",
         "supervision_humaine": "Chaque anomalie est confirmée ou rejetée"},
    ]
    (ARTIFACTS_DIR / "registre_modeles.json").write_text(json.dumps(registre, ensure_ascii=False, indent=2))
    print(f"Registre écrit ({version}) dans {ARTIFACTS_DIR}")


if __name__ == "__main__":
    main()
