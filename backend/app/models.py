"""Modèle de données de la plateforme intégrée GRC + SMQ du CRI Souss-Massa.

Référentiels communs (CPS art. 40-41) : organisation, utilisateurs, processus, documents/procédures,
indicateurs, événements (incidents, réclamations, non-conformités), actions, notifications, historiques.
Les modules GRC et SMQ s'appuient sur ces référentiels : aucun référentiel parallèle.
"""
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def maintenant() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------- Organisation et administration
class Entite(Base):
    __tablename__ = "entites"
    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(160), unique=True)
    sigle: Mapped[str] = mapped_column(String(20))


class Profil(Base):
    """Groupe d'utilisateurs partageant les mêmes droits (CPS exigence 10)."""
    __tablename__ = "profils"
    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(String(300), default="")
    # {"risques": ["CONSULTER","CREER",...], ...}
    permissions: Mapped[dict] = mapped_column(JSON, default=dict)


class Utilisateur(Base):
    __tablename__ = "utilisateurs"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    nom: Mapped[str] = mapped_column(String(120))
    fonction: Mapped[str] = mapped_column(String(160), default="")
    hashed_password: Mapped[str] = mapped_column(String(200))
    profil_id: Mapped[int] = mapped_column(ForeignKey("profils.id"))
    entite_id: Mapped[int | None] = mapped_column(ForeignKey("entites.id"), nullable=True)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    mfa_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfa_actif: Mapped[bool] = mapped_column(Boolean, default=False)
    echecs_connexion: Mapped[int] = mapped_column(Integer, default=0)
    verrouille_jusqu: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    profil: Mapped[Profil] = relationship()
    entite: Mapped[Entite | None] = relationship()


# ---------------------------------------------------------------- Module 1 : processus et procédures
class Processus(Base):
    __tablename__ = "processus"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    nom: Mapped[str] = mapped_column(String(160))
    type: Mapped[str] = mapped_column(String(20))  # MANAGEMENT, REALISATION, SUPPORT
    finalite: Mapped[str] = mapped_column(Text, default="")
    pilote_id: Mapped[int | None] = mapped_column(ForeignKey("utilisateurs.id"), nullable=True)
    entite_id: Mapped[int | None] = mapped_column(ForeignKey("entites.id"), nullable=True)
    entrees: Mapped[str] = mapped_column(Text, default="")
    sorties: Mapped[str] = mapped_column(Text, default="")
    # codes des processus avec lesquels il interagit
    interactions: Mapped[list] = mapped_column(JSON, default=list)
    pilote: Mapped[Utilisateur | None] = relationship()
    entite: Mapped[Entite | None] = relationship()


class Procedure(Base):
    """Information documentée versionnée. Une nouvelle version = une nouvelle ligne liée à la précédente."""
    __tablename__ = "procedures"
    __table_args__ = (UniqueConstraint("reference", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(30), index=True)
    titre: Mapped[str] = mapped_column(String(200))
    type_document: Mapped[str] = mapped_column(String(30), default="PROCEDURE")  # PROCEDURE, INSTRUCTION, FORMULAIRE, POLITIQUE
    processus_id: Mapped[int] = mapped_column(ForeignKey("processus.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)
    statut: Mapped[str] = mapped_column(String(20), default="BROUILLON")  # BROUILLON, EN_VALIDATION, PUBLIEE, ARCHIVEE
    resume: Mapped[str] = mapped_column(Text, default="")
    motif_revision: Mapped[str] = mapped_column(Text, default="")
    redacteur: Mapped[str] = mapped_column(String(120), default="")
    approbateur: Mapped[str | None] = mapped_column(String(120), nullable=True)
    date_publication: Mapped[date | None] = mapped_column(Date, nullable=True)
    date_revue: Mapped[date | None] = mapped_column(Date, nullable=True)
    processus: Mapped[Processus] = relationship()


# ---------------------------------------------------------------- Module 2 : risques
class Risque(Base):
    __tablename__ = "risques"
    __table_args__ = (UniqueConstraint("processus_id", "libelle"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True)
    libelle: Mapped[str] = mapped_column(String(240))
    categorie: Mapped[str] = mapped_column(String(40))  # STRATEGIQUE, OPERATIONNEL, CONFORMITE, FINANCIER, SI, REPUTATION
    processus_id: Mapped[int] = mapped_column(ForeignKey("processus.id"))
    causes: Mapped[str] = mapped_column(Text, default="")
    consequences: Mapped[str] = mapped_column(Text, default="")
    probabilite: Mapped[int] = mapped_column(Integer)  # 1..5
    impact: Mapped[int] = mapped_column(Integer)  # 1..5
    maitrise: Mapped[float] = mapped_column(Float, default=0.0)  # 0..1, calculée depuis l'efficacité des contrôles
    proprietaire: Mapped[str] = mapped_column(String(120), default="")
    strategie: Mapped[str] = mapped_column(String(20), default="REDUIRE")  # REDUIRE, ACCEPTER, TRANSFERER, EVITER
    date_evaluation: Mapped[date] = mapped_column(Date)
    statut: Mapped[str] = mapped_column(String(20), default="ACTIF")
    processus: Mapped[Processus] = relationship()


# ---------------------------------------------------------------- Module 3 : contrôle interne
class Controle(Base):
    __tablename__ = "controles"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(12), unique=True)
    libelle: Mapped[str] = mapped_column(String(240))
    processus_id: Mapped[int] = mapped_column(ForeignKey("processus.id"))
    risque_id: Mapped[int | None] = mapped_column(ForeignKey("risques.id"), nullable=True)
    nature: Mapped[str] = mapped_column(String(20), default="PREVENTIF")  # PREVENTIF, DETECTIF
    mode: Mapped[str] = mapped_column(String(20), default="MANUEL")  # MANUEL, AUTOMATIQUE
    frequence_jours: Mapped[int] = mapped_column(Integer, default=90)
    responsable: Mapped[str] = mapped_column(String(120), default="")
    processus: Mapped[Processus] = relationship()
    risque: Mapped[Risque | None] = relationship()
    tests: Mapped[list["TestControle"]] = relationship(back_populates="controle", order_by="TestControle.date_test")


class TestControle(Base):
    __tablename__ = "tests_controles"
    id: Mapped[int] = mapped_column(primary_key=True)
    controle_id: Mapped[int] = mapped_column(ForeignKey("controles.id"))
    date_test: Mapped[date] = mapped_column(Date)
    resultat: Mapped[str] = mapped_column(String(20))  # EFFICACE, PARTIELLEMENT_EFFICACE, INEFFICACE
    commentaire: Mapped[str] = mapped_column(Text, default="")
    testeur: Mapped[str] = mapped_column(String(120), default="")
    controle: Mapped[Controle] = relationship(back_populates="tests")


# ---------------------------------------------------------------- Module 4 : audits
class Audit(Base):
    __tablename__ = "audits"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(20), unique=True)
    titre: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(20))  # INTERNE, EXTERNE, QUALITE
    processus_id: Mapped[int | None] = mapped_column(ForeignKey("processus.id"), nullable=True)
    auditeur: Mapped[str] = mapped_column(String(160))
    date_debut: Mapped[date] = mapped_column(Date)
    date_fin: Mapped[date] = mapped_column(Date)
    statut: Mapped[str] = mapped_column(String(20), default="PLANIFIE")  # PLANIFIE, EN_COURS, RAPPORT, CLOTURE
    perimetre: Mapped[str] = mapped_column(Text, default="")
    processus: Mapped[Processus | None] = relationship()
    constats: Mapped[list["Constat"]] = relationship(back_populates="audit")


class Constat(Base):
    __tablename__ = "constats"
    id: Mapped[int] = mapped_column(primary_key=True)
    audit_id: Mapped[int] = mapped_column(ForeignKey("audits.id"))
    type: Mapped[str] = mapped_column(String(30))  # NC_MAJEURE, NC_MINEURE, OBSERVATION, POINT_FORT
    description: Mapped[str] = mapped_column(Text)
    exigence_id: Mapped[int | None] = mapped_column(ForeignKey("exigences.id"), nullable=True)
    audit: Mapped[Audit] = relationship(back_populates="constats")


# ---------------------------------------------------------------- Module 5 : comité d'audit et organes de gouvernance
class Instance(Base):
    __tablename__ = "instances"
    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(160), unique=True)
    type: Mapped[str] = mapped_column(String(30))  # CONSEIL, COMITE_AUDIT, COMITE_DIRECTION, REVUE_DIRECTION
    president: Mapped[str] = mapped_column(String(160), default="")
    periodicite: Mapped[str] = mapped_column(String(60), default="")


class Reunion(Base):
    __tablename__ = "reunions"
    id: Mapped[int] = mapped_column(primary_key=True)
    instance_id: Mapped[int] = mapped_column(ForeignKey("instances.id"))
    date_reunion: Mapped[date] = mapped_column(Date)
    ordre_du_jour: Mapped[str] = mapped_column(Text, default="")
    statut: Mapped[str] = mapped_column(String(20), default="PLANIFIEE")  # PLANIFIEE, TENUE, PV_VALIDE
    compte_rendu: Mapped[str] = mapped_column(Text, default="")
    instance: Mapped[Instance] = relationship()
    decisions: Mapped[list["Decision"]] = relationship(back_populates="reunion")


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    reunion_id: Mapped[int] = mapped_column(ForeignKey("reunions.id"))
    libelle: Mapped[str] = mapped_column(Text)
    reunion: Mapped[Reunion] = relationship(back_populates="decisions")


# ---------------------------------------------------------------- Module 6 : conformité (et exigences ISO 9001)
class Exigence(Base):
    """Référentiel juridique et normatif commun (lois, décrets, DNSSI, ISO 9001)."""
    __tablename__ = "exigences"
    __table_args__ = (UniqueConstraint("referentiel", "reference"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    referentiel: Mapped[str] = mapped_column(String(60))  # ISO 9001:2015, Loi 47-18, Loi 09-08, ...
    reference: Mapped[str] = mapped_column(String(40))  # clause ou article
    libelle: Mapped[str] = mapped_column(Text)
    processus_id: Mapped[int | None] = mapped_column(ForeignKey("processus.id"), nullable=True)
    statut: Mapped[str] = mapped_column(String(20), default="NON_EVALUE")  # CONFORME, PARTIEL, NON_CONFORME, NON_EVALUE
    preuve: Mapped[str] = mapped_column(Text, default="")
    date_evaluation: Mapped[date | None] = mapped_column(Date, nullable=True)
    processus: Mapped[Processus | None] = relationship()


# ---------------------------------------------------------------- Module 7 : incidents, réclamations, non-conformités
class Evenement(Base):
    __tablename__ = "evenements"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(20), unique=True)
    type: Mapped[str] = mapped_column(String(20))  # INCIDENT, RECLAMATION, NON_CONFORMITE
    origine: Mapped[str] = mapped_column(String(30), default="INTERNE")  # INVESTISSEUR, INTERNE, AUDIT, PARTENAIRE
    texte: Mapped[str] = mapped_column(Text)
    processus_id: Mapped[int | None] = mapped_column(ForeignKey("processus.id"), nullable=True)
    processus_predit_id: Mapped[int | None] = mapped_column(ForeignKey("processus.id"), nullable=True)
    confiance: Mapped[float | None] = mapped_column(Float, nullable=True)
    modele_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    gravite: Mapped[str] = mapped_column(String(10), default="MINEURE")  # MINEURE, MAJEURE, CRITIQUE
    statut: Mapped[str] = mapped_column(String(20), default="DECLARE")  # DECLARE, A_QUALIFIER, EN_TRAITEMENT, CLOTURE
    date_declaration: Mapped[datetime] = mapped_column(DateTime, default=maintenant)
    date_cloture: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    analyse_causes: Mapped[str] = mapped_column(Text, default="")
    declarant: Mapped[str] = mapped_column(String(120), default="")
    processus: Mapped[Processus | None] = relationship(foreign_keys=[processus_id])
    processus_predit: Mapped[Processus | None] = relationship(foreign_keys=[processus_predit_id])


# ---------------------------------------------------------------- Module 8 : recommandations et plans d'action (référentiel commun)
class Action(Base):
    __tablename__ = "actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)
    libelle: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(20))  # CORRECTIVE, PREVENTIVE, AMELIORATION, TRAITEMENT_RISQUE, RECOMMANDATION
    origine_type: Mapped[str] = mapped_column(String(20))  # CONSTAT, RISQUE, DECISION, EVENEMENT, EXIGENCE, REVUE
    origine_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processus_id: Mapped[int] = mapped_column(ForeignKey("processus.id"))
    responsable: Mapped[str] = mapped_column(String(120))
    priorite: Mapped[str] = mapped_column(String(10), default="MOYENNE")  # BASSE, MOYENNE, HAUTE
    date_creation: Mapped[date] = mapped_column(Date)
    echeance: Mapped[date] = mapped_column(Date)
    avancement: Mapped[float] = mapped_column(Float, default=0.0)  # 0..1
    statut: Mapped[str] = mapped_column(String(20), default="A_LANCER")  # A_LANCER, EN_COURS, A_VALIDER, CLOTUREE, ANNULEE
    justificatif: Mapped[str] = mapped_column(Text, default="")
    valide_par: Mapped[str | None] = mapped_column(String(120), nullable=True)
    date_cloture: Mapped[date | None] = mapped_column(Date, nullable=True)
    efficacite: Mapped[str | None] = mapped_column(String(20), nullable=True)  # EFFICACE, NON_EFFICACE (ISO 10.2)
    nb_relances: Mapped[int] = mapped_column(Integer, default=0)
    risque_retard: Mapped[float | None] = mapped_column(Float, nullable=True)
    facteurs: Mapped[list | None] = mapped_column(JSON, nullable=True)
    processus: Mapped[Processus] = relationship()


# ---------------------------------------------------------------- Modules 9-10 : SMQ, indicateurs et tableaux de bord
class Indicateur(Base):
    __tablename__ = "indicateurs"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    nom: Mapped[str] = mapped_column(String(200))
    unite: Mapped[str] = mapped_column(String(20))
    volet: Mapped[str] = mapped_column(String(10))  # GRC, SMQ
    objectif_qualite: Mapped[bool] = mapped_column(Boolean, default=False)
    processus_id: Mapped[int] = mapped_column(ForeignKey("processus.id"))
    cible: Mapped[float] = mapped_column(Float)
    sens: Mapped[str] = mapped_column(String(10), default="hausse")
    tolerance: Mapped[float] = mapped_column(Float, default=0.10)
    processus: Mapped[Processus] = relationship()
    mesures: Mapped[list["Mesure"]] = relationship(back_populates="indicateur", order_by="Mesure.periode")


class Mesure(Base):
    __tablename__ = "mesures"
    id: Mapped[int] = mapped_column(primary_key=True)
    indicateur_id: Mapped[int] = mapped_column(ForeignKey("indicateurs.id"), index=True)
    periode: Mapped[date] = mapped_column(Date)
    valeur: Mapped[float] = mapped_column(Float)
    indicateur: Mapped[Indicateur] = relationship(back_populates="mesures")


class Anomalie(Base):
    __tablename__ = "anomalies"
    id: Mapped[int] = mapped_column(primary_key=True)
    indicateur_id: Mapped[int] = mapped_column(ForeignKey("indicateurs.id"))
    periode: Mapped[date] = mapped_column(Date)
    valeur: Mapped[float] = mapped_column(Float)
    attendu: Mapped[float] = mapped_column(Float)
    score: Mapped[float] = mapped_column(Float)
    explication: Mapped[str] = mapped_column(Text)
    statut: Mapped[str] = mapped_column(String(20), default="NOUVELLE")
    indicateur: Mapped[Indicateur] = relationship()


# ---------------------------------------------------------------- Fonctions transverses
class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("cle"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    cle: Mapped[str] = mapped_column(String(120))  # anti-doublon : une relance par objet et par jour
    destinataire: Mapped[str] = mapped_column(String(120))
    type: Mapped[str] = mapped_column(String(30))  # ECHEANCE, RETARD, CONTROLE_A_TESTER, RISQUE_A_REEVALUER, DOCUMENT_A_REVOIR
    message: Mapped[str] = mapped_column(Text)
    objet: Mapped[str] = mapped_column(String(60))
    date_creation: Mapped[datetime] = mapped_column(DateTime, default=maintenant)
    lue: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    """Journal des accès et opérations (CPS exigences 14 et 26 : rétention 12 mois minimum)."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=maintenant, index=True)
    acteur: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(40))  # CONSULTATION, CREATION, MODIFICATION, VALIDATION, PUBLICATION, SUPPRESSION, CONNEXION...
    objet: Mapped[str] = mapped_column(String(120))
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
