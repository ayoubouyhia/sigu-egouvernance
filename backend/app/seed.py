"""Données de démonstration du CRI Souss-Massa (fictives, aucune donnée réelle). Usage : python -m app.seed"""
import random
from datetime import date, datetime, timedelta

import numpy as np
from sqlalchemy.orm import Session

from .auth import ACTIONS, MODULES, hash_password, nouveau_secret_totp
from .config import CONFIDENCE_THRESHOLD
from .database import Base, SessionLocal, engine
from .ml import service
from .ml.data_gen import generer_evenements
from .models import (
    Action,
    Audit,
    Constat,
    Controle,
    Decision,
    Entite,
    Evenement,
    Exigence,
    Indicateur,
    Instance,
    Mesure,
    Procedure,
    Processus,
    Profil,
    Reunion,
    Risque,
    TestControle,
    Utilisateur,
)
from .services import (
    generer_relances,
    niveau_risque,
    recalculer_anomalies,
    recalculer_maitrise,
    recalculer_risques_actions,
)

MOT_DE_PASSE_DEMO = "Sigu-CRI-2026!"
TOUT = {m: list(ACTIONS) for m in MODULES}
LECTURE = {m: ["CONSULTER"] for m in MODULES if m != "administration"}

PROFILS = [
    ("Administrateur", "Administration technique, droits et paramétrage (MFA obligatoire)", TOUT),
    ("Direction", "Directrice et comité de direction : consultation globale, validation et publication",
     {m: ["CONSULTER", "VALIDER", "PUBLIER"] for m in MODULES if m != "administration"} | {"actions": ["CONSULTER", "CREER", "VALIDER"]}),
    ("Responsable qualité et risques", "Pilote GRC et SMQ",
     {m: ["CONSULTER", "CREER", "MODIFIER", "VALIDER"] for m in MODULES if m != "administration"}
     | {"processus": ["CONSULTER", "CREER", "MODIFIER", "VALIDER", "PUBLIER"]}),
    ("Auditeur interne", "Missions d'audit, constats, recommandations, contrôle interne",
     LECTURE | {"audits": ["CONSULTER", "CREER", "MODIFIER", "VALIDER"], "controles": ["CONSULTER", "CREER", "MODIFIER"],
                "actions": ["CONSULTER", "CREER", "VALIDER"], "gouvernance": ["CONSULTER", "CREER", "MODIFIER"]}),
    ("Pilote de processus", "Procédures, risques, indicateurs et actions de son processus",
     LECTURE | {"processus": ["CONSULTER", "CREER", "MODIFIER"], "risques": ["CONSULTER", "CREER", "MODIFIER"],
                "evenements": ["CONSULTER", "CREER", "MODIFIER"], "actions": ["CONSULTER", "CREER", "MODIFIER"],
                "indicateurs": ["CONSULTER", "CREER"]}),
    ("Contributeur", "Déclaration d'événements et avancement des actions",
     {"processus": ["CONSULTER"], "evenements": ["CONSULTER", "CREER", "MODIFIER"], "actions": ["CONSULTER", "MODIFIER"],
      "indicateurs": ["CONSULTER"]}),
]

ENTITES = [("Direction Générale", "DG"), ("Pôle Accueil et Accompagnement des Entreprises", "PAAE"),
           ("Pôle Impulsion Économique et Offre Territoriale", "PIEOT"), ("Département Juridique et CRUI", "DJ"),
           ("Département Administratif et Financier", "DAF"), ("Département Systèmes d'Information", "DSI"),
           ("Cellule Audit interne, Qualité et Risques", "CAQR")]

UTILISATEURS = [
    ("admin@crism.ma", "Karim Admin", "Administrateur de la plateforme", "Administrateur", "DSI"),
    ("directrice@crism.ma", "Directrice du CRI", "Directrice par intérim", "Direction", "DG"),
    ("qualite@crism.ma", "Salma Qualité", "Responsable qualité et risques", "Responsable qualité et risques", "CAQR"),
    ("auditeur@crism.ma", "Youssef Audit", "Auditeur interne", "Auditeur interne", "CAQR"),
    ("pilote.crui@crism.ma", "Nadia Instruction", "Chef du service Instruction et CRUI", "Pilote de processus", "DJ"),
    ("agent@crism.ma", "Omar Accueil", "Chargé d'accueil investisseurs", "Contributeur", "PAAE"),
]

PROCESSUS = [
    ("P01", "Pilotage stratégique", "MANAGEMENT", "DG", "directrice@crism.ma", ["P02", "P03", "R04"]),
    ("P02", "Management de la qualité et amélioration continue", "MANAGEMENT", "CAQR", "qualite@crism.ma", ["P01", "P03"]),
    ("P03", "Gestion des risques, contrôle interne et audit", "MANAGEMENT", "CAQR", "auditeur@crism.ma", ["P01", "P02"]),
    ("R01", "Accueil et orientation des investisseurs", "REALISATION", "PAAE", "agent@crism.ma", ["R02", "R03"]),
    ("R02", "Instruction des dossiers d'investissement (CRUI)", "REALISATION", "DJ", "pilote.crui@crism.ma", ["R01", "R04", "R06"]),
    ("R03", "Création d'entreprises", "REALISATION", "PAAE", "agent@crism.ma", ["R01", "S04"]),
    ("R04", "Accompagnement et suivi des projets", "REALISATION", "PAAE", None, ["R02", "R05"]),
    ("R05", "Promotion territoriale et offre foncière", "REALISATION", "PIEOT", None, ["R04"]),
    ("R06", "Résolution des litiges et recours des investisseurs", "REALISATION", "DJ", "pilote.crui@crism.ma", ["R02"]),
    ("S01", "Achats et marchés", "SUPPORT", "DAF", None, ["S03"]),
    ("S02", "Ressources humaines et compétences", "SUPPORT", "DAF", None, ["P02"]),
    ("S03", "Finances et comptabilité", "SUPPORT", "DAF", None, ["S01"]),
    ("S04", "Systèmes d'information", "SUPPORT", "DSI", "admin@crism.ma", ["R03", "S05"]),
    ("S05", "Gestion documentaire et archivage", "SUPPORT", "DSI", None, ["P02", "S04"]),
]

PROCEDURES = [
    ("PR-R01-01", "Accueil physique et téléphonique des investisseurs", "R01", 3),
    ("PR-R02-01", "Instruction des demandes d'autorisation et saisine de la CRUI", "R02", 4),
    ("PR-R02-02", "Notification et motivation des décisions de la CRUI", "R02", 2),
    ("PR-R03-01", "Création d'entreprise en ligne", "R03", 2),
    ("PR-R04-01", "Suivi post-approbation des projets d'investissement", "R04", 1),
    ("PR-R06-01", "Traitement des recours des investisseurs", "R06", 1),
    ("PR-P02-01", "Maîtrise des informations documentées", "P02", 3),
    ("PR-P02-02", "Traitement des non-conformités et actions correctives", "P02", 2),
    ("PR-P02-03", "Revue de direction", "P02", 1),
    ("PR-P03-01", "Gestion des risques et cotation", "P03", 2),
    ("PR-P03-02", "Charte et programme d'audit interne", "P03", 1),
    ("PR-S01-01", "Passation et suivi des marchés publics", "S01", 2),
    ("PR-S04-01", "Gestion des habilitations et des accès au SI", "S04", 2),
    ("PR-S04-02", "Sauvegarde et restauration des données", "S04", 1),
]

RISQUES = [
    ("RSK-01", "Dépassement des délais légaux d'instruction des dossiers d'investissement", "CONFORMITE", "R02", 4, 4, "pilote.crui"),
    ("RSK-02", "Décision de la CRUI insuffisamment motivée exposant à des recours", "CONFORMITE", "R02", 3, 4, "pilote.crui"),
    ("RSK-03", "Perte ou altération de dossiers d'investisseurs", "OPERATIONNEL", "S05", 2, 5, "admin"),
    ("RSK-04", "Indisponibilité prolongée des services en ligne", "SI", "S04", 3, 4, "admin"),
    ("RSK-05", "Intrusion ou fuite de données personnelles d'investisseurs", "SI", "S04", 2, 5, "admin"),
    ("RSK-06", "Information erronée donnée à l'investisseur lors de l'accueil", "REPUTATION", "R01", 3, 3, "agent"),
    ("RSK-07", "Conflit d'intérêts dans l'instruction d'un dossier", "CONFORMITE", "R02", 2, 5, "pilote.crui"),
    ("RSK-08", "Non-respect des règles de la commande publique", "CONFORMITE", "S01", 2, 4, "qualite"),
    ("RSK-09", "Absence de suivi des projets approuvés et des engagements", "OPERATIONNEL", "R04", 4, 3, "qualite"),
    ("RSK-10", "Offre foncière publiée non mise à jour", "REPUTATION", "R05", 3, 3, "qualite"),
    ("RSK-11", "Perte de compétences clés (départ d'agents)", "OPERATIONNEL", "S02", 3, 3, "qualite"),
    ("RSK-12", "Écart entre engagements budgétaires et réalisations", "FINANCIER", "S03", 2, 3, "qualite"),
    ("RSK-13", "Recours non traités dans les délais", "CONFORMITE", "R06", 3, 4, "pilote.crui"),
    ("RSK-14", "Objectifs stratégiques non déclinés en plans d'action", "STRATEGIQUE", "P01", 2, 4, "directrice"),
    ("RSK-15", "Recommandations d'audit non mises en œuvre", "OPERATIONNEL", "P03", 4, 3, "auditeur"),
    ("RSK-16", "Procédures obsolètes appliquées par les agents", "OPERATIONNEL", "P02", 3, 2, "qualite"),
    ("RSK-17", "Création d'entreprise bloquée par une erreur de saisie", "OPERATIONNEL", "R03", 3, 2, "agent"),
    ("RSK-18", "Non-conformité au traitement des données personnelles (loi 09-08)", "CONFORMITE", "S04", 2, 4, "admin"),
]

CONTROLES = [
    ("CTL-01", "Revue hebdomadaire des dossiers proches du délai légal", "R02", "RSK-01", "DETECTIF", 7),
    ("CTL-02", "Tableau d'alerte automatique des délais d'instruction", "R02", "RSK-01", "PREVENTIF", 30),
    ("CTL-03", "Visa juridique de la motivation avant notification", "R02", "RSK-02", "PREVENTIF", 30),
    ("CTL-04", "Déclaration d'absence de conflit d'intérêts par dossier", "R02", "RSK-07", "PREVENTIF", 90),
    ("CTL-05", "Sauvegarde quotidienne et test de restauration mensuel", "S04", "RSK-03", "PREVENTIF", 30),
    ("CTL-06", "Supervision 24/7 et alertes de disponibilité", "S04", "RSK-04", "DETECTIF", 30),
    ("CTL-07", "Revue trimestrielle des habilitations", "S04", "RSK-05", "DETECTIF", 90),
    ("CTL-08", "Scan de vulnérabilités trimestriel", "S04", "RSK-05", "DETECTIF", 90),
    ("CTL-09", "Fiches réponses validées pour l'accueil", "R01", "RSK-06", "PREVENTIF", 180),
    ("CTL-10", "Contrôle de régularité des dossiers de marchés", "S01", "RSK-08", "PREVENTIF", 90),
    ("CTL-11", "Point trimestriel de suivi des conventions d'investissement", "R04", "RSK-09", "DETECTIF", 90),
    ("CTL-12", "Mise à jour mensuelle de la carte du foncier", "R05", "RSK-10", "PREVENTIF", 30),
    ("CTL-13", "Rapprochement budgétaire mensuel", "S03", "RSK-12", "DETECTIF", 30),
    ("CTL-14", "Suivi des recours dans un registre daté", "R06", "RSK-13", "DETECTIF", 30),
    ("CTL-15", "Revue trimestrielle du taux de mise en œuvre des recommandations", "P03", "RSK-15", "DETECTIF", 90),
    ("CTL-16", "Revue biennale des procédures publiées", "P02", "RSK-16", "PREVENTIF", 365),
    ("CTL-17", "Registre des traitements et déclarations CNDP", "S04", "RSK-18", "PREVENTIF", 365),
]

ISO = [("4.1", "Compréhension de l'organisme et de son contexte", "P01"), ("4.2", "Besoins et attentes des parties intéressées", "P01"),
       ("4.3", "Domaine d'application du SMQ", "P02"), ("4.4", "SMQ et ses processus", "P02"),
       ("5.1", "Leadership et engagement", "P01"), ("5.2", "Politique qualité", "P01"), ("5.3", "Rôles, responsabilités et autorités", "P01"),
       ("6.1", "Actions face aux risques et opportunités", "P03"), ("6.2", "Objectifs qualité et planification", "P02"),
       ("6.3", "Planification des modifications", "P02"), ("7.1", "Ressources", "S02"), ("7.2", "Compétences", "S02"),
       ("7.3", "Sensibilisation", "S02"), ("7.4", "Communication", "P01"), ("7.5", "Informations documentées", "S05"),
       ("8.1", "Planification et maîtrise opérationnelles", "R02"), ("8.2", "Exigences relatives aux services", "R01"),
       ("8.4", "Maîtrise des prestataires externes", "S01"), ("8.5", "Production et prestation de service", "R02"),
       ("8.7", "Maîtrise des éléments de sortie non conformes", "P02"), ("9.1", "Surveillance, mesure, analyse et évaluation", "P02"),
       ("9.2", "Audit interne", "P03"), ("9.3", "Revue de direction", "P01"), ("10.2", "Non-conformité et action corrective", "P02"),
       ("10.3", "Amélioration continue", "P02")]

REGLEMENTAIRE = [
    ("Loi 47-18 (CRI et CRUI)", "Art. 29", "Délai d'instruction des demandes par la CRUI et notification de la décision", "R02"),
    ("Loi 47-18 (CRI et CRUI)", "Art. 31", "Motivation des décisions défavorables de la CRUI", "R02"),
    ("Loi 47-18 (CRI et CRUI)", "Art. 32", "Recours contre les décisions de la CRUI", "R06"),
    ("Loi 47-18 (CRI et CRUI)", "Art. 4", "Guichet unique et accompagnement des investisseurs", "R01"),
    ("Loi 09-08 (données personnelles)", "Art. 12", "Déclaration préalable des traitements à la CNDP", "S04"),
    ("Loi 09-08 (données personnelles)", "Art. 23", "Sécurité et confidentialité des traitements", "S04"),
    ("Loi 31-13 (accès à l'information)", "Art. 10", "Publication proactive des informations", "P01"),
    ("Loi 69-00 (contrôle financier)", "Art. 17", "Contrôle d'accompagnement des établissements publics", "S03"),
    ("Décret 2-22-431 (marchés publics)", "Art. 19", "Procédures de passation des marchés", "S01"),
    ("DNSSI", "Ch. 5", "Contrôle d'accès et journalisation des systèmes d'information", "S04"),
    ("DNSSI", "Ch. 9", "Sauvegarde et continuité d'activité", "S04"),
]

# code, nom, unité, volet, objectif qualité, processus, cible, sens, base, tendance/mois, saison, bruit
INDICATEURS = [
    ("DEL-INST", "Délai moyen d'instruction des dossiers d'investissement", "jours", "SMQ", True, "R02", 30, "baisse", 44, -0.35, 3, 2.5),
    ("TX-DELAI", "Dossiers traités dans les délais réglementaires", "%", "SMQ", True, "R02", 90, "hausse", 72, 0.45, 3, 2.5),
    ("DEL-CREA", "Délai moyen de création d'entreprise", "jours", "SMQ", True, "R03", 5, "baisse", 9, -0.1, 0.6, 0.5),
    ("SAT-INV", "Taux de satisfaction des investisseurs", "%", "SMQ", True, "P02", 85, "hausse", 68, 0.4, 2, 2.0),
    ("DEL-REC", "Délai moyen de traitement des réclamations", "jours", "SMQ", True, "P02", 10, "baisse", 19, -0.2, 1.5, 1.2),
    ("TX-FORM", "Réalisation du plan de formation", "%", "SMQ", False, "S02", 90, "hausse", 60, 0.6, 8, 3.0),
    ("TX-RECO", "Mise en œuvre des recommandations d'audit", "%", "GRC", False, "P03", 85, "hausse", 48, 0.9, 0, 3.0),
    ("TX-CTRL", "Contrôles internes jugés efficaces", "%", "GRC", False, "P03", 90, "hausse", 70, 0.4, 0, 2.5),
    ("TX-CONF", "Taux de conformité réglementaire", "%", "GRC", False, "P03", 95, "hausse", 78, 0.35, 0, 1.5),
    ("DISPO-SI", "Disponibilité des services en ligne", "%", "GRC", False, "S04", 99.5, "hausse", 98.6, 0.02, 0.2, 0.25),
]

AMBIGUS = ["Personne ne répond depuis lundi, c'est inadmissible", "Je souhaite un rendez-vous avec la directrice",
           "bghit nchki 3la wa7d lmouwadaf", "أريد معرفة مآل طلبي السابق", "Le service est trop lent, aucune suite donnée",
           "3afakom chofo lina chi 7al", "Merci de me rappeler, dossier toujours en attente"]


def _mois(n: int) -> list[date]:
    d, out = date.today().replace(day=1), []
    for _ in range(n):
        d = (d - timedelta(days=1)).replace(day=1)
        out.append(d)
    return out[::-1]


def seed(db: Session):
    rng, rnd, today = np.random.default_rng(2026), random.Random(2026), date.today()
    profils = {nom: Profil(nom=nom, description=desc, permissions=perm) for nom, desc, perm in PROFILS}
    entites = {sigle: Entite(nom=nom, sigle=sigle) for nom, sigle in ENTITES}
    db.add_all([*profils.values(), *entites.values()])
    db.flush()
    users = {}
    for email, nom, fonction, profil, ent in UTILISATEURS:
        u = Utilisateur(email=email, nom=nom, fonction=fonction, profil_id=profils[profil].id, entite_id=entites[ent].id,
                        hashed_password=hash_password(MOT_DE_PASSE_DEMO),
                        mfa_secret=nouveau_secret_totp() if profil == "Administrateur" else None)
        db.add(u)
        users[email.split("@")[0]] = u
    db.flush()
    nom_de = {k: u.nom for k, u in users.items()}

    procs = {}
    for code, nom, typ, ent, pilote, inter in PROCESSUS:
        p = Processus(code=code, nom=nom, type=typ, entite_id=entites[ent].id, interactions=inter,
                      pilote_id=users[pilote.split("@")[0]].id if pilote else None,
                      finalite=f"Garantir la maîtrise du processus « {nom} » au service des investisseurs et du CRI.")
        db.add(p)
        procs[code] = p
    db.flush()

    for ref, titre, code, nb in PROCEDURES:
        for v in range(1, nb + 1):
            pub = today - timedelta(days=int(rng.integers(30, 400)) + (nb - v) * 380)
            db.add(Procedure(reference=ref, titre=titre, processus_id=procs[code].id, version=v,
                             statut="PUBLIEE" if v == nb else "ARCHIVEE", redacteur="Salma Qualité", approbateur="Directrice du CRI",
                             resume=f"Décrit les étapes, responsabilités et enregistrements du sous-processus « {titre} ».",
                             motif_revision="" if v == 1 else "Mise à jour suite à audit et retour d'expérience",
                             date_publication=pub, date_revue=pub + timedelta(days=730)))
    db.add(Procedure(reference="PR-R02-01", titre="Instruction des demandes d'autorisation et saisine de la CRUI",
                     processus_id=procs["R02"].id, version=5, statut="EN_VALIDATION", redacteur="Nadia Instruction",
                     motif_revision="Intégration de la plateforme CRUI dématérialisée", resume="Version 5 en circuit de validation."))

    risques = {}
    for code, lib, cat, pc, p, i, prop in RISQUES:
        r = Risque(code=code, libelle=lib, categorie=cat, processus_id=procs[pc].id, probabilite=p, impact=i,
                   proprietaire=nom_de[prop], date_evaluation=today - timedelta(days=int(rng.integers(20, 420))),
                   causes="Charge de travail, outils non intégrés, dépendance à des acteurs externes.",
                   consequences="Retard pour l'investisseur, contentieux, atteinte à l'image du CRI.")
        db.add(r)
        risques[code] = r
    db.flush()

    poids = {"EFFICACE": 0.62, "PARTIELLEMENT_EFFICACE": 0.26, "INEFFICACE": 0.12}
    for code, lib, pc, rc, nat, freq in CONTROLES:
        c = Controle(code=code, libelle=lib, processus_id=procs[pc].id, risque_id=risques[rc].id, nature=nat,
                     frequence_jours=freq, responsable=risques[rc].proprietaire, mode="AUTOMATIQUE" if code in ("CTL-02", "CTL-06") else "MANUEL")
        db.add(c)
        db.flush()
        d = today - timedelta(days=360)
        while d < today - timedelta(days=freq * 0.3):
            db.add(TestControle(controle_id=c.id, date_test=d, testeur="Youssef Audit",
                                resultat=rnd.choices(list(poids), weights=list(poids.values()))[0]))
            d += timedelta(days=freq + int(rng.integers(-3, 40)))
    db.flush()
    for r in risques.values():
        recalculer_maitrise(db, r.id)

    exig = {}
    for ref, lib, pc in ISO:
        e = Exigence(referentiel="ISO 9001:2015", reference=ref, libelle=lib, processus_id=procs[pc].id,
                     statut=rnd.choices(["CONFORME", "PARTIEL", "NON_CONFORME"], weights=[0.6, 0.3, 0.1])[0],
                     date_evaluation=today - timedelta(days=int(rng.integers(10, 200))), preuve="Revue documentaire et entretiens")
        db.add(e)
        exig[ref] = e
    for refl, art, lib, pc in REGLEMENTAIRE:
        db.add(Exigence(referentiel=refl, reference=art, libelle=lib, processus_id=procs[pc].id,
                        statut=rnd.choices(["CONFORME", "PARTIEL", "NON_CONFORME", "NON_EVALUE"], weights=[0.55, 0.25, 0.1, 0.1])[0],
                        date_evaluation=today - timedelta(days=int(rng.integers(10, 300)))))
    db.flush()

    audits_def = [
        ("AUD-2026-01", "Audit interne du processus d'instruction CRUI", "INTERNE", "R02", "Youssef Audit", -210, "CLOTURE"),
        ("AUD-2026-02", "Audit de sécurité du système d'information", "EXTERNE", "S04", "Cabinet externe agréé DGSSI", -150, "CLOTURE"),
        ("AUD-2026-03", "Audit qualité ISO 9001 à blanc", "QUALITE", "P02", "Salma Qualité", -90, "CLOTURE"),
        ("AUD-2026-04", "Audit des achats et marchés", "INTERNE", "S01", "Youssef Audit", -30, "RAPPORT"),
        ("AUD-2026-05", "Audit du suivi post-approbation", "INTERNE", "R04", "Youssef Audit", 20, "PLANIFIE"),
    ]
    constats = {"AUD-2026-01": [("NC_MAJEURE", "12 % des dossiers dépassent le délai légal d'instruction sans alerte.", None),
                                ("NC_MINEURE", "Motivation incomplète de 3 avis défavorables sur 20 échantillonnés.", None),
                                ("POINT_FORT", "Traçabilité complète des saisines de la commission.", None)],
                "AUD-2026-02": [("NC_MAJEURE", "Absence de MFA sur les comptes d'administration.", None),
                                ("NC_MINEURE", "Test de restauration des sauvegardes non documenté.", None)],
                "AUD-2026-03": [("NC_MINEURE", "Objectifs qualité non déclinés par processus.", "6.2"),
                                ("OBSERVATION", "La revue de direction ne couvre pas la performance des prestataires.", "9.3"),
                                ("NC_MINEURE", "Efficacité des actions correctives non évaluée.", "10.2")],
                "AUD-2026-04": [("OBSERVATION", "Délais de paiement proches du plafond réglementaire.", None)]}
    audits = {}
    for ref, titre, typ, pc, auditeur, decal, statut in audits_def:
        a = Audit(reference=ref, titre=titre, type=typ, processus_id=procs[pc].id, auditeur=auditeur, statut=statut,
                  date_debut=today + timedelta(days=decal), date_fin=today + timedelta(days=decal + 10), perimetre=titre)
        db.add(a)
        db.flush()
        audits[ref] = a
        for t, desc, er in constats.get(ref, []):
            db.add(Constat(audit_id=a.id, type=t, description=desc, exigence_id=exig[er].id if er else None))
    db.flush()

    insts = {}
    for nom, typ, pres, per in [("Conseil d'administration", "CONSEIL", "Wali de la région", "2 fois par an"),
                                ("Comité d'audit", "COMITE_AUDIT", "Administrateur indépendant", "Trimestrielle"),
                                ("Comité de direction", "COMITE_DIRECTION", "Directrice du CRI", "Mensuelle"),
                                ("Revue de direction qualité", "REVUE_DIRECTION", "Directrice du CRI", "Annuelle")]:
        insts[typ] = Instance(nom=nom, type=typ, president=pres, periodicite=per)
        db.add(insts[typ])
    db.flush()
    reunions = []
    for typ, decal, odj, statut in [("COMITE_AUDIT", -200, "Rapport d'audit CRUI ; plan d'audit annuel", "PV_VALIDE"),
                                    ("COMITE_AUDIT", -110, "Rapport d'audit sécurité SI ; suivi des recommandations", "PV_VALIDE"),
                                    ("REVUE_DIRECTION", -300, "Revue de direction annuelle", "PV_VALIDE"),
                                    ("CONSEIL", -60, "Arrêté des comptes ; rapport d'activité", "PV_VALIDE"),
                                    ("COMITE_DIRECTION", -20, "Point mensuel délais CRUI ; plan d'action qualité", "TENUE"),
                                    ("COMITE_AUDIT", 25, "Suivi des recommandations ; cartographie des risques", "PLANIFIEE")]:
        r = Reunion(instance_id=insts[typ].id, date_reunion=today + timedelta(days=decal), ordre_du_jour=odj, statut=statut)
        db.add(r)
        reunions.append(r)
    db.flush()

    # Actions issues des origines réelles (référentiel commun)
    def action(origine, oid, lib, pc, resp, typ, prio, debut, duree, statut, avancement, eff=None):
        creation = today - timedelta(days=debut)
        a = Action(code=f"ACT-{creation.year}-{len(acts) + 1:04d}", libelle=lib, type=typ, origine_type=origine, origine_id=oid,
                   processus_id=procs[pc].id, responsable=resp, priorite=prio, date_creation=creation,
                   echeance=creation + timedelta(days=duree), statut=statut, avancement=avancement,
                   nb_relances=int(rng.poisson(1.2)) if statut != "CLOTUREE" else 0, efficacite=eff,
                   justificatif="Preuves déposées dans la GED" if statut in ("A_VALIDER", "CLOTUREE") else "",
                   valide_par="Directrice du CRI" if statut == "CLOTUREE" else None,
                   date_cloture=creation + timedelta(days=int(duree * rng.uniform(0.7, 1.4))) if statut == "CLOTUREE" else None)
        db.add(a)
        acts.append(a)
    acts: list[Action] = []
    gabarits = [
        ("CONSTAT", "Mettre en place une alerte automatique à J-10 du délai légal d'instruction", "R02", "Nadia Instruction", "RECOMMANDATION"),
        ("CONSTAT", "Former les instructeurs à la motivation des avis défavorables", "R02", "Nadia Instruction", "RECOMMANDATION"),
        ("CONSTAT", "Activer la MFA sur tous les comptes d'administration", "S04", "Karim Admin", "RECOMMANDATION"),
        ("CONSTAT", "Documenter et planifier un test mensuel de restauration", "S04", "Karim Admin", "RECOMMANDATION"),
        ("CONSTAT", "Décliner les objectifs qualité par processus", "P02", "Salma Qualité", "CORRECTIVE"),
        ("CONSTAT", "Évaluer systématiquement l'efficacité des actions correctives", "P02", "Salma Qualité", "CORRECTIVE"),
        ("RISQUE", "Recruter deux instructeurs pour absorber le pic de dossiers", "R02", "Directrice du CRI", "TRAITEMENT_RISQUE"),
        ("RISQUE", "Mettre en place un plan de continuité d'activité du SI", "S04", "Karim Admin", "TRAITEMENT_RISQUE"),
        ("RISQUE", "Formaliser la déclaration d'absence de conflit d'intérêts", "R02", "Nadia Instruction", "TRAITEMENT_RISQUE"),
        ("RISQUE", "Mettre en place une revue trimestrielle des conventions", "R04", "Salma Qualité", "TRAITEMENT_RISQUE"),
        ("RISQUE", "Publier une carte du foncier synchronisée avec les aménageurs", "R05", "Salma Qualité", "TRAITEMENT_RISQUE"),
        ("RISQUE", "Plan de transfert de compétences pour les postes clés", "S02", "Salma Qualité", "TRAITEMENT_RISQUE"),
        ("DECISION", "Présenter au comité d'audit un tableau de suivi des recommandations", "P03", "Youssef Audit", "AMELIORATION"),
        ("DECISION", "Lancer la certification ISO 9001 du processus d'instruction", "P02", "Salma Qualité", "AMELIORATION"),
        ("DECISION", "Réduire le délai moyen d'instruction à 30 jours", "R02", "Nadia Instruction", "AMELIORATION"),
        ("REVUE", "Mesurer la satisfaction des investisseurs chaque trimestre", "P02", "Salma Qualité", "AMELIORATION"),
        ("REVUE", "Intégrer la performance des prestataires dans la revue de direction", "P02", "Salma Qualité", "AMELIORATION"),
        ("EXIGENCE", "Déclarer à la CNDP le traitement des dossiers investisseurs", "S04", "Karim Admin", "CORRECTIVE"),
        ("EXIGENCE", "Publier les délais et pièces requises sur le portail (loi 31-13)", "P01", "Omar Accueil", "CORRECTIVE"),
        ("EVENEMENT", "Corriger le formulaire de création d'entreprise en ligne", "R03", "Omar Accueil", "CORRECTIVE"),
        ("EVENEMENT", "Mettre à jour les fiches réponses de l'accueil", "R01", "Omar Accueil", "CORRECTIVE"),
        ("EVENEMENT", "Rappeler les investisseurs dont le recours dépasse 30 jours", "R06", "Nadia Instruction", "CORRECTIVE"),
    ]
    for k in range(70):
        origine, lib, pc, resp, typ = gabarits[k % len(gabarits)]
        lib = lib if k < len(gabarits) else f"{lib} (lot {k // len(gabarits) + 1})"
        duree = int(rng.integers(30, 180))
        cloturee = rnd.random() < 0.55
        debut = int(duree * rng.uniform(1.2, 2.5)) if cloturee else int(duree * rng.uniform(0.1, 1.15))
        ecoule = debut / duree
        if cloturee:
            statut, av, eff = "CLOTUREE", 1.0, (rnd.choices(["EFFICACE", "NON_EFFICACE"], weights=[0.8, 0.2])[0] if typ == "CORRECTIVE" else None)
        else:
            av = float(np.clip(min(ecoule, 1) * rng.uniform(0.6, 1.15), 0, 0.95))
            statut, eff = ("A_VALIDER", None) if av > 0.9 and rnd.random() < 0.5 else (("EN_COURS" if av > 0 else "A_LANCER"), None)
            if statut == "A_VALIDER":
                av = 1.0
        action(origine, None, lib, pc, resp, typ, rnd.choice(["BASSE", "MOYENNE", "MOYENNE", "HAUTE"]), debut, duree, statut, round(av, 2), eff)
    db.flush()
    for r in reunions:
        if r.statut != "PLANIFIEE":
            db.add(Decision(reunion_id=r.id, libelle=f"Valider l'ordre du jour : {r.ordre_du_jour.split(';')[0]}"))
            db.add(Decision(reunion_id=r.id, libelle="Assurer le suivi des actions décidées lors de la prochaine séance"))

    mois = _mois(36)
    for code, nom, unite, volet, oq, pc, cible, sens, base, tend, amp, bruit in INDICATEURS:
        k = Indicateur(code=code, nom=nom, unite=unite, volet=volet, objectif_qualite=oq, processus_id=procs[pc].id,
                       cible=cible, sens=sens, tolerance=0.02 if code == "DISPO-SI" else 0.10)
        db.add(k)
        db.flush()
        t = np.arange(len(mois))
        vals = base + tend * t + amp * np.sin(2 * np.pi * (t % 12) / 12 - np.pi / 2) + rng.normal(0, bruit, len(t))
        if code in ("DEL-INST", "SAT-INV", "DISPO-SI", "TX-RECO"):
            vals[int(rng.integers(14, 33))] += (-1 if sens == "hausse" else 1) * 8 * bruit
        for d, v in zip(mois, vals):
            v = max(0.5, float(v))
            db.add(Mesure(indicateur_id=k.id, periode=d, valeur=round(min(100, v) if unite == "%" else v, 2)))
    db.commit()

    df = generer_evenements(n=380, seed=99)
    textes = list(df.texte) + [t for t in AMBIGUS for _ in range(3)]
    version = service.version_modele("classifieur_evenements")
    for n, texte in enumerate(textes, start=1):
        depot = datetime.now() - timedelta(days=float(rng.uniform(0, 240)), hours=float(rng.uniform(0, 24)))
        pred = service.classer_evenement(texte)
        p = procs.get(pred["processus"])
        ambigu = texte in AMBIGUS
        age = (datetime.now() - depot).days
        if ambigu:
            depot = datetime.now() - timedelta(days=float(rng.uniform(0, 10)))
        a_qualifier = pred["confiance"] < CONFIDENCE_THRESHOLD
        if not ambigu and (age > 25 or rnd.random() < 0.3):
            statut, cloture = "CLOTURE", depot + timedelta(days=float(np.clip(rng.gamma(2.2, 5), 0.5, max(1, age))))
        else:
            statut, cloture = ("A_QUALIFIER" if a_qualifier else rnd.choice(["DECLARE", "EN_TRAITEMENT"])), None
        typ = rnd.choices(["RECLAMATION", "INCIDENT", "NON_CONFORMITE"], weights=[0.65, 0.25, 0.10])[0]
        db.add(Evenement(reference=f"EVT-{depot.year}-{n:05d}", type=typ, origine="INVESTISSEUR" if typ == "RECLAMATION" else "INTERNE",
                         texte=texte, processus_id=None if statut == "A_QUALIFIER" else (p.id if p else None),
                         processus_predit_id=p.id if p else None, confiance=pred["confiance"], modele_version=version,
                         gravite=pred["gravite"], statut=statut, date_declaration=depot, date_cloture=cloture,
                         declarant="Données de démonstration"))
    db.commit()
    recalculer_risques_actions(db)
    recalculer_anomalies(db)
    generer_relances(db)
    assert all(niveau_risque(r.probabilite * r.impact) for r in risques.values())


def init_db(force: bool = False):
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        if force:
            Base.metadata.drop_all(engine)
            Base.metadata.create_all(engine)
        if not db.query(Entite).first():
            seed(db)
    finally:
        db.close()


if __name__ == "__main__":
    init_db(force=True)
    print("Base initialisée avec les données de démonstration du CRI Souss-Massa.")
