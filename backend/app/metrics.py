"""Métriques Prometheus : techniques (HTTP) et métier/IA (prédictions, confiance)."""
from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter("sigu_http_requests_total", "Requêtes HTTP", ["method", "route", "status"])
HTTP_LATENCY = Histogram("sigu_http_request_seconds", "Latence des requêtes HTTP", ["route"])
PREDICTIONS = Counter("sigu_predictions_total", "Prédictions des modèles IA", ["modele", "resultat"])
CONFIANCE = Histogram("sigu_classification_confiance", "Confiance du classifieur de réclamations",
                      buckets=[0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0])
REVUE_HUMAINE = Counter("sigu_revue_humaine_total", "Réclamations envoyées en revue humaine (faible confiance)")
