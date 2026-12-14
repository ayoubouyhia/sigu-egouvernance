# SIGU · Système intelligent de pilotage, de suivi et d'évaluation de la gouvernance (E-Gouvernance)

Projet du module **Déploiement de projet intelligent**. Il répond à l'appel d'offres « Mise en place d'un système
intelligent intégrant des outils de pilotage, de suivi et d'évaluation de la gouvernance (E-Gouvernance) », lot unique.
Contexte retenu : une **commune marocaine** (données entièrement synthétiques).

## Fonctionnalités

| Volet | Écran | IA intégrée |
|---|---|---|
| **Pilotage** | Tableau de bord : indice de gouvernance, scores par axe, 9 KPI avec statut et tendance | — |
| **Suivi des indicateurs** | Historique 36 mois, cible, prévision à 6 mois avec intervalle | Prévision Holt-Winters (backtest MAPE et comparaison au modèle naïf), détection d'anomalies (régression de Huber + z-score robuste) |
| **Suivi des projets du PAC** | Portefeuille, avancement, consommation budgétaire | Probabilité de retard (Gradient Boosting) + explication locale des facteurs |
| **Réclamations citoyennes** | Portail public, file de revue, statistiques | Classification FR / arabe / darija + routage vers le service + détection d'urgence ; revue humaine sous 55 % de confiance |
| **Évaluation** | Classement des directions sur 3 dimensions | Utilise les sorties des modèles |
| **IA et MLOps** | Registre des modèles, surveillance (confiance, PSI, exactitude terrain), anomalies à qualifier, réentraînement, journal d'audit | Gouvernance de l'IA |

## Architecture

```
 Navigateur ──► frontend (React + Nginx :8080) ──/api──► backend (FastAPI :8000) ──► PostgreSQL
                                                         │  modèles scikit-learn / statsmodels (artefacts versionnés)
                                                         └─/metrics──► Prometheus (:9090) ──► Grafana (:3000)
```

* **backend/** : API REST FastAPI, SQLAlchemy, JWT + RBAC (ADMIN, DIR, CTRL, AGENT), piste d'audit, métriques Prometheus.
* **backend/app/ml/** : génération des données, entraînement (`train.py`), inférence (`service.py`), registre des modèles.
* **frontend/** : React 18 + Vite + Recharts, servi par Nginx (reverse proxy vers l'API).
* **monitoring/** : configuration Prometheus et tableau de bord Grafana provisionné.
* **.github/workflows/ci.yml** : lint, entraînement, **porte qualité des modèles**, tests, build et publication des images.

## Lancer le projet

### Option 1 : Docker (déploiement complet)

```bash
cp .env.example .env
docker compose up -d --build
```

| Service | URL |
|---|---|
| Application | http://localhost:8080 |
| Portail citoyen | http://localhost:8080/citoyen |
| API (Swagger) | http://localhost:8000/docs |
| Prometheus | http://localhost:9090 |
| Grafana (tableau de bord « SIGU ») | http://localhost:3000 |

### Option 2 : développement local

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m app.ml.train      # entraîne les modèles et écrit le registre
.venv/bin/python -m app.seed          # (ré)initialise la base de démonstration
.venv/bin/uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install && npm run dev            # http://localhost:5173
```

Tests : `cd backend && .venv/bin/python -m pytest -q`

## Comptes de démonstration

Mot de passe commun (valeur de test, à ne jamais utiliser en production) : `Sigu2026!`

| E-mail | Rôle | Droits |
|---|---|---|
| president@commune.ma | DIR | Lecture globale, mise à jour des projets |
| controle@commune.ma | CTRL | + qualification des anomalies, validation des réclamations |
| agent@commune.ma | AGENT | Traitement et validation des réclamations |
| admin@commune.ma | ADMIN | Tout, dont le réentraînement des modèles |

## Performances des modèles (données synthétiques)

| Modèle | Métrique | Valeur |
|---|---|---|
| Classifieur de réclamations | F1 macro sur **formulations jamais vues** | 0,85 (FR 0,82 · darija 0,82 · arabe 0,53) |
| Risque de retard des projets | ROC-AUC | 0,70 |
| Prévision KPI | MAPE backtest 6 mois | 2,7 à 13,8 % selon le KPI ; meilleur que le naïf saisonnier sur les 9 KPI |

Limites assumées : les données sont synthétiques. L'arabe standard est le point faible du classifieur (peu de
formulations). En production, il faudrait réentraîner sur les réclamations archivées de la commune et passer à
un modèle pré-entraîné (AraBERT / DarijaBERT).
