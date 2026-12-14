"""Tests d'intégration : un test par exigence vérifiable du CPS (exécutés en CI sur une base SQLite temporaire)."""
import os
import tempfile
from datetime import date, timedelta

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["LOG_DIR"] = tempfile.mkdtemp()

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import code_totp  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Utilisateur  # noqa: E402
from app.seed import MOT_DE_PASSE_DEMO  # noqa: E402

API = "/api/v1"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def h(client, email):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": MOT_DE_PASSE_DEMO})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def h_admin(client):
    r = client.post(f"{API}/auth/login", json={"email": "admin@crism.ma", "password": MOT_DE_PASSE_DEMO}).json()
    assert r["mfa_requis"]
    secret = SessionLocal().query(Utilisateur).filter_by(email="admin@crism.ma").first().mfa_secret
    tok = client.post(f"{API}/auth/mfa", json={"challenge": r["challenge"], "code": code_totp(secret)}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_sante_et_metriques(client):
    assert client.get("/health").json()["statut"] == "ok"
    assert "sigu_http_requests_total" in client.get("/metrics").text


def test_authentification_obligatoire(client):
    assert client.get(f"{API}/risques").status_code == 401


def test_mfa_obligatoire_pour_administrateur(client):  # exigence 24
    r = client.post(f"{API}/auth/login", json={"email": "admin@crism.ma", "password": MOT_DE_PASSE_DEMO}).json()
    assert r["mfa_requis"] and "access_token" not in r
    assert client.post(f"{API}/auth/mfa", json={"challenge": r["challenge"], "code": "000000"}).status_code == 401
    assert client.get(f"{API}/utilisateurs", headers=h_admin(client)).status_code == 200


def test_verrouillage_apres_cinq_echecs(client):  # OWASP : force brute
    for _ in range(5):
        client.post(f"{API}/auth/login", json={"email": "agent@crism.ma", "password": "mauvais"})
    r = client.post(f"{API}/auth/login", json={"email": "agent@crism.ma", "password": MOT_DE_PASSE_DEMO})
    assert r.status_code == 423
    admin = h_admin(client)
    uid = next(u["id"] for u in client.get(f"{API}/utilisateurs", headers=admin).json() if u["email"] == "agent@crism.ma")
    client.patch(f"{API}/utilisateurs/{uid}", json={"deverrouiller": True}, headers=admin)
    assert client.post(f"{API}/auth/login", json={"email": "agent@crism.ma", "password": MOT_DE_PASSE_DEMO}).status_code == 200


def test_droits_par_action(client):  # exigence 10
    agent = h(client, "agent@crism.ma")
    assert client.get(f"{API}/evenements", headers=agent).status_code == 200
    assert client.get(f"{API}/risques", headers=agent).status_code == 403
    pilote = h(client, "pilote.crui@crism.ma")
    rid = client.get(f"{API}/risques", headers=pilote).json()[0]["id"]
    assert client.delete(f"{API}/risques/{rid}", headers=pilote).status_code == 403


def test_cartographie_relie_les_modules(client):  # phase 3.2 : relations processus / risques / contrôles / audits...
    carto = client.get(f"{API}/cartographie", headers=h(client, "directrice@crism.ma")).json()
    r02 = next(p for p in carto if p["code"] == "R02")
    assert r02["relations"]["risques"] > 0 and r02["relations"]["controles"] > 0 and r02["relations"]["audits"] > 0


def test_versions_et_circuit_de_validation_des_procedures(client):  # module 1
    q = h(client, "qualite@crism.ma")
    procs = client.get(f"{API}/procedures", headers=q).json()
    en_val = next(p for p in procs if p["statut"] == "EN_VALIDATION")
    assert client.post(f"{API}/procedures/{en_val["id"]}/publier", headers=h(client, "pilote.crui@crism.ma")).status_code == 403
    pub = client.post(f"{API}/procedures/{en_val['id']}/publier", headers=h(client, "directrice@crism.ma")).json()
    assert pub["statut"] == "PUBLIEE"
    versions = client.get(f"{API}/procedures-historique/{pub['reference']}", headers=q).json()
    assert [v["statut"] for v in versions].count("PUBLIEE") == 1


def test_controle_de_saisie_et_doublons(client):  # exigence 09
    q = h(client, "qualite@crism.ma")
    r = client.get(f"{API}/risques", headers=q).json()[0]
    corps = {"code": "RSK-99", "libelle": r["libelle"], "categorie": "SI", "processus_id": r["processus_id"],
             "probabilite": 3, "impact": 3, "proprietaire": "Test"}
    assert client.post(f"{API}/risques", json=corps, headers=q).status_code == 409
    assert client.post(f"{API}/risques", json={**corps, "libelle": "Nouveau risque", "probabilite": 7}, headers=q).status_code == 422


def test_test_de_controle_met_a_jour_la_maitrise(client):  # module 3
    a = h(client, "auditeur@crism.ma")
    c = next(c for c in client.get(f"{API}/controles", headers=a).json() if c["risque_id"])
    client.post(f"{API}/controles/{c['id']}/tests", json={"resultat": "INEFFICACE"}, headers=a)
    r = client.get(f"{API}/risques/{c['risque_id']}", headers=h(client, "qualite@crism.ma")).json()
    assert r["criticite_residuelle"] <= r["criticite_brute"]


def test_constat_nc_alimente_evenements_et_recommandation(client):  # modules 4, 7, 8 sans double saisie
    a = h(client, "auditeur@crism.ma")
    audit = next(x for x in client.get(f"{API}/audits", headers=a).json() if x["statut"] == "RAPPORT")
    c = client.post(f"{API}/audits/{audit['id']}/constats", json={"type": "NC_MINEURE",
                    "description": "Pièces justificatives manquantes dans 2 dossiers de marché."}, headers=a).json()
    reco = client.post(f"{API}/constats/{c['id']}/recommandation", json={"libelle": "Compléter la check-list des pièces",
                       "responsable": "Salma Qualité", "echeance": str(date.today() + timedelta(days=60))}, headers=a).json()
    assert reco["code"].startswith("ACT-")
    evts = client.get(f"{API}/evenements?type=NON_CONFORMITE", headers=a).json()
    assert any("Pièces justificatives" in e["texte"] for e in evts)


def test_ecart_de_conformite_exige_une_action(client):  # module 6
    d = h(client, "directrice@crism.ma")
    e = client.get(f"{API}/exigences", headers=d).json()[0]
    assert client.post(f"{API}/exigences/{e['id']}/evaluer", json={"statut": "PARTIEL", "preuve": "Revue documentaire"},
                       headers=d).status_code == 422


def test_portail_investisseur_classe_et_affecte(client):  # module 7 + IA
    r = client.post(f"{API}/public/reclamations", json={"texte": "Urgent : la commission CRUI n'a toujours pas statué sur mon dossier, mon projet est à l'arrêt"})
    assert r.status_code == 201
    d = r.json()
    assert d["gravite"] == "CRITIQUE" and "Instruction" in d["service"]
    assert client.get(f"{API}/public/reclamations/{d['numero_suivi']}").status_code == 200
    again = client.post(f"{API}/public/reclamations", json={"texte": "Urgent : la commission CRUI n'a toujours pas statué sur mon dossier, mon projet est à l'arrêt"})
    assert again.status_code == 409


def test_classification_darija_et_arabe(client):
    ag = h(client, "agent@crism.ma")
    assert client.post(f"{API}/ia/classer", json={"texte": "la plateforme ma khdamach, ma9dertch nhet dossier"}, headers=ag).json()["processus"] == "S04"
    assert client.post(f"{API}/ia/classer", json={"texte": "تأخر أداء فاتورتي من طرف المركز"}, headers=ag).json()["processus"] == "S01"


def test_cloture_action_separation_des_taches(client):  # module 8 + ISO 10.2
    q = h(client, "qualite@crism.ma")
    a = client.post(f"{API}/actions", json={"libelle": "Réviser la fiche d'accueil", "type": "CORRECTIVE", "processus_id": 1,
                    "responsable": "Directrice du CRI", "echeance": str(date.today() + timedelta(days=30))}, headers=q).json()
    assert client.patch(f"{API}/actions/{a['id']}", json={"statut": "A_VALIDER"}, headers=q).status_code == 422  # justificatif
    client.patch(f"{API}/actions/{a['id']}", json={"statut": "A_VALIDER", "justificatif": "Fiche v2 publiée"}, headers=q)
    d = h(client, "directrice@crism.ma")
    assert client.post(f"{API}/actions/{a['id']}/cloture", json={"decision": "VALIDER", "efficacite": "EFFICACE"},
                       headers=d).status_code == 403  # le responsable ne valide pas sa propre action
    assert client.post(f"{API}/actions/{a['id']}/cloture", json={"decision": "VALIDER"}, headers=q).status_code == 422  # efficacité
    ok = client.post(f"{API}/actions/{a['id']}/cloture", json={"decision": "VALIDER", "efficacite": "EFFICACE"}, headers=q).json()
    assert ok["statut"] == "CLOTUREE"


def test_risque_de_retard_et_relances(client):
    q = h(client, "qualite@crism.ma")
    ouvertes = client.get(f"{API}/actions?statut=OUVERTES", headers=q).json()
    assert all(0 <= a["risque_retard"] <= 1 for a in ouvertes)
    assert client.post(f"{API}/relances", headers=q).status_code == 200
    notif = client.get(f"{API}/notifications", headers=h(client, "pilote.crui@crism.ma")).json()
    assert isinstance(notif, list)


def test_tableau_de_bord_et_revue_de_direction(client):  # modules 9, 10
    d = h(client, "directrice@crism.ma")
    tb = client.get(f"{API}/tableau-de-bord", headers=d).json()
    assert tb["grc"]["risques_actifs"] > 0 and tb["smq"]["objectifs_qualite"] > 0
    revue = client.get(f"{API}/qualite/revue-direction", headers=d).json()
    assert [s["ref"] for s in revue["sections"]][:2] == ["9.3.2 a", "9.3.2 b"] and len(revue["sections"]) == 12
    k = client.get(f"{API}/indicateurs", headers=d).json()[0]
    assert len(client.get(f"{API}/indicateurs/{k['id']}", headers=d).json()["prevision"]["points"]) == 6


def test_journalisation_des_consultations_et_export(client):  # exigences 12 et 14
    q = h(client, "qualite@crism.ma")
    pid = client.get(f"{API}/procedures", headers=q).json()[0]["id"]
    client.get(f"{API}/procedures/{pid}", headers=q)
    journal = client.get(f"{API}/journal?action=CONSULTATION", headers=h_admin(client)).json()
    assert any(e["objet"] == f"procedures:{pid}" for e in journal)
    csv = client.get(f"{API}/export/risques.csv", headers=q)
    assert csv.status_code == 200 and "libelle" in csv.text


def test_import_exigences_ignore_les_doublons(client):
    q = h(client, "qualite@crism.ma")
    contenu = "referentiel;reference;libelle\nISO 9001:2015;4.1;Doublon attendu\nLoi 47-18 (CRI et CRUI);Art. 40;Nouvelle exigence importée\n"
    r = client.post(f"{API}/import/exigences", files={"fichier": ("ex.csv", contenu.encode(), "text/csv")}, headers=q).json()
    assert r["ajoutees"] == 1 and r["doublons_ignores"] == 1
