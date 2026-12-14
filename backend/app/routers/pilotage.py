"""Modules 9 (SMQ) et 10 (indicateurs et tableaux de bord) : restitutions consolidées GRC et SMQ,
prévision des indicateurs, revue de direction ISO 9001 § 9.3 préparée automatiquement."""
from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import audit, require
from ..database import get_db
from ..indicateurs import resume_indicateur
from ..ml import service
from ..models import (
    Action,
    Anomalie,
    Audit,
    Controle,
    Decision,
    Evenement,
    Exigence,
    Indicateur,
    Instance,
    Procedure,
    Reunion,
    Risque,
    Utilisateur,
)
from ..services import OUVERTES, niveau_risque

router = APIRouter(tags=["Tableaux de bord, indicateurs et SMQ"])


def _taux(num, den):
    return round(num / den, 3) if den else None


def _conformite(db: Session, referentiel: str | None = None) -> float | None:
    q = db.query(Exigence).filter(Exigence.statut != "NON_EVALUE")
    if referentiel:
        q = q.filter(Exigence.referentiel == referentiel)
    ex = q.all()
    return _taux(sum(1 if e.statut == "CONFORME" else 0.5 if e.statut == "PARTIEL" else 0 for e in ex), len(ex))


@router.get("/tableau-de-bord")
def tableau_de_bord(db: Session = Depends(get_db), _: Utilisateur = Depends(require("indicateurs"))):
    risques = db.query(Risque).filter_by(statut="ACTIF").all()
    matrice = Counter((r.probabilite, r.impact) for r in risques)
    plans = {a.origine_id for a in db.query(Action).filter_by(origine_type="RISQUE")}
    controles = db.query(Controle).all()
    testes = [c for c in controles if c.tests]
    efficaces = sum(1 for c in testes if c.tests[-1].resultat == "EFFICACE")
    retard_test = sum(1 for c in controles if (c.tests[-1].date_test if c.tests else date.min) + timedelta(days=c.frequence_jours) < date.today())
    actions = db.query(Action).all()
    ouvertes = [a for a in actions if a.statut in OUVERTES]
    recos = [a for a in actions if a.type == "RECOMMANDATION"]
    correctives = [a for a in actions if a.type == "CORRECTIVE" and a.statut == "CLOTUREE"]
    evts = db.query(Evenement).all()
    depuis = date.today() - timedelta(days=30)
    indicateurs = [resume_indicateur(k) for k in db.query(Indicateur).order_by(Indicateur.volet, Indicateur.code)]
    objectifs = [k for k in indicateurs if k["objectif_qualite"]]
    derniere_revue = (db.query(Reunion).join(Instance).filter(Instance.type == "REVUE_DIRECTION", Reunion.statut != "PLANIFIEE")
                      .order_by(Reunion.date_reunion.desc()).first())
    return {
        "grc": {
            "risques_actifs": len(risques),
            "risques_par_niveau": dict(Counter(niveau_risque(r.probabilite * r.impact) for r in risques)),
            "risques_critiques_sans_plan": sum(1 for r in risques if niveau_risque(r.probabilite * r.impact) == "CRITIQUE" and r.id not in plans),
            "matrice": [{"probabilite": p, "impact": i, "nombre": n} for (p, i), n in matrice.items()],
            "controles": len(controles), "taux_controles_efficaces": _taux(efficaces, len(testes)), "controles_en_retard_de_test": retard_test,
            "audits_en_cours": db.query(Audit).filter(Audit.statut.in_(["EN_COURS", "RAPPORT"])).count(),
            "audits_planifies": db.query(Audit).filter_by(statut="PLANIFIE").count(),
            "taux_realisation_recommandations": _taux(sum(1 for a in recos if a.statut == "CLOTUREE"), len(recos)),
            "taux_conformite_reglementaire": _conformite(db) ,
        },
        "smq": {
            "taux_conformite_iso9001": _conformite(db, "ISO 9001:2015"),
            "objectifs_qualite_atteints": sum(1 for k in objectifs if k["statut"] == "VERT"), "objectifs_qualite": len(objectifs),
            "nc_ouvertes": sum(1 for e in evts if e.type == "NON_CONFORMITE" and e.statut != "CLOTURE"),
            "efficacite_actions_correctives": _taux(sum(1 for a in correctives if a.efficacite == "EFFICACE"),
                                                    sum(1 for a in correctives if a.efficacite)),
            "procedures_publiees": db.query(Procedure).filter_by(statut="PUBLIEE").count(),
            "procedures_a_revoir": db.query(Procedure).filter(Procedure.statut == "PUBLIEE", Procedure.date_revue < date.today()).count(),
            "derniere_revue_direction": derniere_revue.date_reunion.isoformat() if derniere_revue else None,
        },
        "actions": {
            "ouvertes": len(ouvertes), "en_retard": sum(1 for a in ouvertes if a.echeance < date.today()),
            "a_valider": sum(1 for a in ouvertes if a.statut == "A_VALIDER"),
            "risque_retard_eleve": sum(1 for a in ouvertes if (a.risque_retard or 0) >= 0.7),
            "par_origine": dict(Counter(a.origine_type for a in ouvertes)),
        },
        "evenements": {
            "ouverts": sum(1 for e in evts if e.statut != "CLOTURE"),
            "a_qualifier": sum(1 for e in evts if e.statut == "A_QUALIFIER"),
            "recus_30j": dict(Counter(e.type for e in evts if e.date_declaration.date() >= depuis)),
            "delai_moyen_cloture_jours": round(sum((e.date_cloture - e.date_declaration).days for e in evts if e.date_cloture)
                                               / max(1, sum(1 for e in evts if e.date_cloture)), 1),
        },
        "indicateurs": indicateurs,
        "anomalies_ouvertes": db.query(Anomalie).filter_by(statut="NOUVELLE").count(),
    }


@router.get("/indicateurs")
def liste_indicateurs(db: Session = Depends(get_db), _: Utilisateur = Depends(require("indicateurs"))):
    return [resume_indicateur(k) for k in db.query(Indicateur).order_by(Indicateur.volet, Indicateur.code)]


@router.get("/indicateurs/{kid}")
def detail_indicateur(kid: int, db: Session = Depends(get_db), _: Utilisateur = Depends(require("indicateurs"))):
    k = db.get(Indicateur, kid)
    if not k:
        raise HTTPException(404, "Indicateur introuvable")
    dates, valeurs = [m.periode for m in k.mesures], [m.valeur for m in k.mesures]
    return {**resume_indicateur(k),
            "historique": [{"periode": d.isoformat(), "valeur": v} for d, v in zip(dates, valeurs)],
            "prevision": service.prevoir(dates, valeurs, horizon=6),
            "anomalies": [{"id": a.id, "periode": a.periode.isoformat(), "valeur": a.valeur, "statut": a.statut}
                          for a in db.query(Anomalie).filter_by(indicateur_id=k.id)]}


class MesureIn(BaseModel):
    periode: date
    valeur: float = Field(ge=0, le=1_000_000)


@router.post("/indicateurs/{kid}/mesures", status_code=201)
def saisir_mesure(kid: int, body: MesureIn, request: Request, db: Session = Depends(get_db),
                  user: Utilisateur = Depends(require("indicateurs", "CREER"))):
    from ..models import Mesure
    k = db.get(Indicateur, kid)
    if not k:
        raise HTTPException(404, "Indicateur introuvable")
    periode = body.periode.replace(day=1)
    if db.query(Mesure).filter_by(indicateur_id=kid, periode=periode).first():
        raise HTTPException(409, "Doublon : une mesure existe déjà pour ce mois")
    db.add(Mesure(indicateur_id=kid, periode=periode, valeur=body.valeur))
    db.commit()
    audit(db, user.email, "CREATION", f"mesure:{k.code}:{periode.isoformat()}", {"valeur": body.valeur}, request)
    return resume_indicateur(db.get(Indicateur, kid))


@router.get("/qualite/iso9001")
def etat_iso(db: Session = Depends(get_db), _: Utilisateur = Depends(require("qualite"))):
    """État des exigences ISO 9001:2015 par chapitre (4 à 10)."""
    chapitres = {"4": "Contexte de l'organisme", "5": "Leadership", "6": "Planification", "7": "Support",
                 "8": "Réalisation des activités opérationnelles", "9": "Évaluation des performances", "10": "Amélioration"}
    out = []
    for num, titre in chapitres.items():
        ex = [e for e in db.query(Exigence).filter_by(referentiel="ISO 9001:2015") if e.reference.split(".")[0] == num]
        out.append({"chapitre": num, "titre": titre, "exigences": [{"id": e.id, "reference": e.reference, "libelle": e.libelle,
                    "statut": e.statut, "processus_code": e.processus.code if e.processus else None} for e in ex],
                    "conformes": sum(1 for e in ex if e.statut == "CONFORME"), "total": len(ex)})
    return out


@router.get("/qualite/revue-direction")
def elements_revue(request: Request, db: Session = Depends(get_db), user: Utilisateur = Depends(require("qualite"))):
    """Éléments d'entrée de la revue de direction (ISO 9001 § 9.3.2), compilés depuis les référentiels communs."""
    precedente = (db.query(Reunion).join(Instance).filter(Instance.type == "REVUE_DIRECTION", Reunion.statut != "PLANIFIEE")
                  .order_by(Reunion.date_reunion.desc()).first())
    depuis = precedente.date_reunion if precedente else date.today() - timedelta(days=365)
    decisions = db.query(Decision).filter(Decision.reunion_id == precedente.id).all() if precedente else []
    actions_revue = db.query(Action).filter(Action.origine_type.in_(["REVUE", "DECISION"])).all()
    indicateurs = [resume_indicateur(k) for k in db.query(Indicateur)]
    objectifs = [k for k in indicateurs if k["objectif_qualite"]]
    sat = next((k for k in indicateurs if k["code"] == "SAT-INV"), None)
    recl = db.query(Evenement).filter(Evenement.type == "RECLAMATION", Evenement.date_declaration >= depuis).all()
    nc = db.query(Evenement).filter(Evenement.type == "NON_CONFORMITE", Evenement.date_declaration >= depuis).all()
    correctives = db.query(Action).filter(Action.type == "CORRECTIVE").all()
    audits = db.query(Audit).filter(Audit.date_debut >= depuis).all()
    constats = Counter(c.type for a in audits for c in a.constats)
    risques = db.query(Risque).filter_by(statut="ACTIF").all()
    plans = db.query(Action).filter_by(origine_type="RISQUE").all()
    achats = [e for e in recl if e.processus and e.processus.code == "S01"]
    formation = next((k for k in indicateurs if k["code"] == "TX-FORM"), None)
    par_proc = Counter(e.processus.nom for e in recl + nc if e.processus)
    a_risque = [a for a in db.query(Action).filter(Action.statut.in_(OUVERTES)) if (a.risque_retard or 0) >= 0.7]
    audit(db, user.email, "CONSULTATION", "revue_direction:elements_entree", request=request)

    def nb(v):
        return f"{v:,.1f}".replace(",", " ").replace(".", ",").replace(",0", "") if isinstance(v, float) else str(v)

    def ligne(k):
        return f"{k['nom']} : {nb(k['valeur'])} {k['unite']} (cible {nb(float(k['cible']))})"
    return {
        "periode": {"depuis": depuis.isoformat(), "jusqu_au": date.today().isoformat()},
        "sections": [
            {"ref": "9.3.2 a", "titre": "État des actions décidées lors des revues précédentes",
             "faits": [f"{len(decisions)} décision(s) lors de la revue du {precedente.date_reunion.isoformat()}" if precedente else "Aucune revue précédente",
                       f"{sum(1 for a in actions_revue if a.statut == 'CLOTUREE')} action(s) issue(s) des revues et instances clôturée(s) sur {len(actions_revue)}"]},
            {"ref": "9.3.2 b", "titre": "Modifications des enjeux externes et internes",
             "faits": [f"{sum(1 for r in risques if r.date_evaluation >= depuis)} risque(s) créé(s) ou réévalué(s) depuis la dernière revue",
                       f"{sum(1 for r in risques if niveau_risque(r.probabilite * r.impact) == 'CRITIQUE')} risque(s) critique(s) actif(s)"]},
            {"ref": "9.3.2 c 1", "titre": "Satisfaction des investisseurs et retours des parties intéressées",
             "faits": [ligne(sat) if sat else "Indicateur de satisfaction non renseigné",
                       f"{len(recl)} réclamation(s) reçue(s), dont {sum(1 for e in recl if e.statut == 'CLOTURE')} clôturée(s)"]},
            {"ref": "9.3.2 c 2", "titre": "Atteinte des objectifs qualité",
             "faits": [f"{sum(1 for k in objectifs if k['statut'] == 'VERT')} objectif(s) atteint(s) sur {len(objectifs)}"]
             + [ligne(k) for k in objectifs if k["statut"] == "ROUGE"]},
            {"ref": "9.3.2 c 3", "titre": "Performance des processus et conformité des prestations",
             "faits": [f"{k['processus_code']} · {ligne(k)} · {k['statut']}" for k in indicateurs if not k["objectif_qualite"]][:6]},
            {"ref": "9.3.2 c 4", "titre": "Non-conformités et actions correctives",
             "faits": [f"{len(nc)} non-conformité(s) sur la période",
                       f"{sum(1 for a in correctives if a.statut == 'CLOTUREE')} action(s) corrective(s) clôturée(s), "
                       f"{sum(1 for a in correctives if a.efficacite == 'EFFICACE')} jugée(s) efficace(s)"]},
            {"ref": "9.3.2 c 5", "titre": "Résultats de la surveillance et de la mesure",
             "faits": [f"{db.query(Anomalie).filter_by(statut='NOUVELLE').count()} anomalie(s) d'indicateur à qualifier",
                       f"{sum(1 for k in indicateurs if k['statut'] == 'ROUGE')} indicateur(s) hors cible sur {len(indicateurs)}"]},
            {"ref": "9.3.2 c 6", "titre": "Résultats des audits",
             "faits": [f"{len(audits)} audit(s) réalisé(s) ou en cours",
                       f"{constats.get('NC_MAJEURE', 0)} NC majeure(s), {constats.get('NC_MINEURE', 0)} NC mineure(s), "
                       f"{constats.get('OBSERVATION', 0)} observation(s), {constats.get('POINT_FORT', 0)} point(s) fort(s)"]},
            {"ref": "9.3.2 c 7", "titre": "Performance des prestataires externes",
             "faits": [f"{len(achats)} réclamation(s) liée(s) aux achats et marchés"]},
            {"ref": "9.3.2 d", "titre": "Adéquation des ressources", "faits": [ligne(formation)] if formation else []},
            {"ref": "9.3.2 e", "titre": "Efficacité des actions face aux risques et opportunités",
             "faits": [f"{len(plans)} plan(s) de traitement, dont {sum(1 for a in plans if a.statut == 'CLOTUREE')} clôturé(s)",
                       f"Maîtrise moyenne des risques par les contrôles : {round(sum(r.maitrise for r in risques) / max(1, len(risques)) * 100)} %"]},
            {"ref": "9.3.2 f", "titre": "Opportunités d'amélioration (proposées par l'analyse)",
             "faits": [f"Processus le plus cité dans les réclamations et NC : {p} ({n})" for p, n in par_proc.most_common(2)]
             + [f"{len(a_risque)} action(s) ouverte(s) à risque de retard élevé selon le modèle : prioriser les relances"]},
        ],
    }
