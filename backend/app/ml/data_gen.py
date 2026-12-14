"""Jeux de données synthétiques (aucune donnée réelle du CRI) :

- incidents et réclamations d'investisseurs en français, arabe et darija, étiquetés par processus concerné ;
- historique d'actions (correctives, recommandations, plans de traitement) clôturées, avec étiquette de retard.
"""
import random

import numpy as np
import pandas as pd

# code processus -> formulations par langue
CATEGORIES = {
    "R01": {  # Accueil et orientation des investisseurs
        "fr": ["personne ne m'a reçu au guichet du CRI", "on m'a donné de mauvaises informations sur les démarches",
               "attente très longue à l'accueil", "impossible de joindre le centre par téléphone",
               "aucune réponse à mon courriel de demande d'information", "le conseiller ne connaissait pas la procédure"],
        "ar": ["لم يستقبلني أحد في شباك المركز", "انتظار طويل في الاستقبال", "لا أحد يجيب على الهاتف",
               "لم أتلق أي جواب على طلب المعلومات"],
        "da": ["ma kayn hta wahed f l'accueil", "tsnnit bzaf f l'accueil dyal CRI", "telephone ma kayjawbch",
               "3titkom email w ma jawbonich"],
    },
    "R02": {  # Instruction des dossiers d'investissement (CRUI)
        "fr": ["mon dossier d'investissement est bloqué depuis trois mois", "la commission CRUI n'a toujours pas statué",
               "avis défavorable sans motivation de la commission", "délai d'instruction dépassé pour mon projet",
               "pièces complémentaires demandées plusieurs fois", "aucune notification de la décision de la commission régionale"],
        "ar": ["ملف الاستثمار متوقف منذ ثلاثة أشهر", "اللجنة الجهوية الموحدة لم تبت في ملفي", "رأي غير موافق بدون تعليل",
               "تجاوز آجال دراسة الملف"],
        "da": ["dossier dyali wa9ef hadi 3 chhour", "la commission ma jawbatch 3la projet dyali",
               "rfdo lia dossier bla sabab", "tal lwe9t dyal dirasat dossier"],
    },
    "R03": {  # Création d'entreprise
        "fr": ["la création de ma société en ligne n'aboutit pas", "certificat négatif refusé sans explication",
               "erreur dans l'immatriculation au registre de commerce", "le dossier de création d'entreprise est incomplet selon vous",
               "retard dans la délivrance de l'identifiant commun", "statuts de la SARL rejetés plusieurs fois"],
        "ar": ["إنشاء شركتي عبر الإنترنت لم ينجح", "رفض الشهادة السلبية بدون تفسير", "خطأ في التسجيل بالسجل التجاري",
               "تأخر في تسليم المعرف الموحد"],
        "da": ["creation dyal charika online ma kmlatch", "certificat negatif rfdouh", "ghalat f registre de commerce",
               "ICE ma wslnich hta daba"],
    },
    "R04": {  # Accompagnement et suivi des projets
        "fr": ["aucun suivi de mon projet après l'approbation", "je n'ai pas été accompagné pour la mise en œuvre",
               "la convention d'investissement n'est pas suivie", "pas de point d'étape avec le chargé d'affaires",
               "demande d'accompagnement restée sans suite", "les incitations promises ne sont pas versées"],
        "ar": ["لا يوجد تتبع لمشروعي بعد الموافقة", "لم أستفد من المواكبة", "التحفيزات الموعودة لم تصرف",
               "طلب المواكبة بقي بدون جواب"],
        "da": ["ma tab3ouch projet dyali mn ba3d", "ma 3awnonich f lmachrou3", "l'aide li w3dona biha ma jatch",
               "chargé d'affaires ma bqach kayjawb"],
    },
    "R05": {  # Promotion territoriale et offre foncière
        "fr": ["aucune information sur le foncier disponible dans la zone industrielle", "le lot de terrain proposé est déjà occupé",
               "la carte des zones d'activité n'est pas à jour", "prix du foncier différent de celui annoncé",
               "pas de réponse à ma demande de terrain", "le parc industriel n'a pas les réseaux annoncés"],
        "ar": ["لا توجد معلومات عن العقار المتوفر في المنطقة الصناعية", "البقعة الأرضية المقترحة مشغولة",
               "ثمن العقار مختلف عن المعلن", "لا جواب على طلب البقعة"],
        "da": ["ma kaynach ma3loumat 3la l'ard f zone industrielle", "l'ard li 3tawni deja m3amra",
               "taman dyal l'ard machi bhal li galo", "ma jawbonich 3la demande dyal l'ard"],
    },
    "R06": {  # Litiges et recours des investisseurs
        "fr": ["je conteste la décision de rejet et demande un recours", "litige avec l'administration sur mon autorisation",
               "demande de médiation avec la commune restée sans suite", "recours déposé il y a deux mois sans réponse",
               "désaccord sur l'interprétation de la loi 47-18", "conflit avec un service déconcentré sur mon projet"],
        "ar": ["أطعن في قرار الرفض وأطلب إعادة النظر", "نزاع مع الإدارة حول الرخصة", "طلب الوساطة مع الجماعة بقي بدون جواب",
               "طعن مقدم منذ شهرين بدون رد"],
        "da": ["bghit ndir recours 3la rfd", "3ndi mochkil m3a l'administration 3la rokhsa", "talabt wasata m3a jama3a w walou",
               "drt recours hadi chahrin w ma jawbonich"],
    },
    "S04": {  # Systèmes d'information
        "fr": ["la plateforme en ligne est inaccessible", "impossible de déposer mon dossier sur le portail, erreur serveur",
               "le site du CRI affiche une page blanche", "mot de passe du portail investisseur impossible à réinitialiser",
               "les pièces jointes ne se téléchargent pas", "panne du système de gestion des dossiers"],
        "ar": ["المنصة الإلكترونية غير متاحة", "لا يمكن إيداع الملف في البوابة", "الموقع لا يشتغل",
               "لا يمكن تحميل الوثائق"],
        "da": ["la plateforme ma khdamach", "ma9dertch nhet dossier f site, erreur", "site dyal CRI tay7", "ma9dertch nbdl mot de passe"],
    },
    "S01": {  # Achats et marchés
        "fr": ["retard de paiement de ma facture par le CRI", "le cahier des charges de l'appel d'offres est ambigu",
               "réclamation sur le résultat de l'appel d'offres", "bon de commande non honoré",
               "caution provisoire non restituée", "décompte de mon marché non validé"],
        "ar": ["تأخر أداء فاتورتي", "دفتر التحملات غامض", "شكاية حول نتيجة طلب العروض", "الضمانة المؤقتة لم ترجع"],
        "da": ["facture dyali ma tkhlsatch", "cahier des charges machi wad7", "nchki 3la natija dyal l'appel d'offres",
               "caution ma rjatlich"],
    },
}

LEXIQUE = {
    "R01": ["accueil", "guichet", "orientation", "information", "استقبال", "معلومات", "l'accueil", "ma3loumat"],
    "R02": ["CRUI", "commission", "instruction", "dossier", "اللجنة", "ملف", "dossier", "commission"],
    "R03": ["création", "société", "registre", "certificat", "شركة", "سجل", "charika", "ICE"],
    "R04": ["suivi", "accompagnement", "convention", "incitations", "مواكبة", "تحفيزات", "tab3", "l'aide"],
    "R05": ["foncier", "terrain", "zone industrielle", "lot", "عقار", "بقعة", "l'ard", "zone"],
    "R06": ["recours", "litige", "médiation", "contestation", "طعن", "نزاع", "recours", "mochkil"],
    "S04": ["plateforme", "portail", "site", "panne", "منصة", "موقع", "site", "erreur"],
    "S01": ["facture", "marché", "appel d'offres", "paiement", "فاتورة", "صفقة", "facture", "caution"],
}

PREFIXES = {
    "fr": ["", "Bonjour, ", "Madame la Directrice, ", "Je signale que ", "Urgent : ", "Depuis plusieurs semaines, "],
    "ar": ["", "السلام عليكم، ", "السيدة المديرة، ", "عاجل: ", "منذ أسابيع "],
    "da": ["", "salam, ", "3afakom ", "daroori: ", "hadi chi simanat "],
}
SUFFIXES = {
    "fr": ["", ". Merci de votre retour.", ". Mon projet est à l'arrêt.", ". Cela me cause un préjudice financier."],
    "ar": ["", ". شكرا.", ". مشروعي متوقف.", ". هذا يسبب لي خسارة."],
    "da": ["", ". chokran.", ". projet dyali wa9ef.", ". kankhsar flous."],
}

GRAVITE_CRITIQUE = ["à l'arrêt", "préjudice", "urgent", "متوقف", "خسارة", "عاجل", "wa9ef", "kankhsar", "daroori",
                    "inaccessible", "panne", "tay7"]


def generer_evenements(n: int = 4000, seed: int = 42) -> pd.DataFrame:
    rng = random.Random(seed)
    rows = []
    cats = list(CATEGORIES)
    for _ in range(n):
        cat = rng.choice(cats)
        langue = rng.choices(["fr", "ar", "da"], weights=[0.5, 0.25, 0.25])[0]
        corps = rng.choice(CATEGORIES[cat][langue])
        texte = rng.choice(PREFIXES[langue]) + corps + rng.choice(SUFFIXES[langue])
        if rng.random() < 0.6:
            texte += " (" + " ".join(rng.sample(LEXIQUE[cat], k=2)) + ")"
        if rng.random() < 0.08:
            autre = rng.choice([x for x in ("fr", "ar", "da") if x != langue])
            texte += " " + rng.choice(CATEGORIES[cat][autre])
        rows.append({"texte": texte, "categorie": cat, "langue": langue, "formulation": corps})
    return pd.DataFrame(rows)


def detecter_gravite(texte: str) -> str:
    t = texte.lower()
    return "CRITIQUE" if any(m in t for m in GRAVITE_CRITIQUE) else "MINEURE"


TYPES_ACTION = ["CORRECTIVE", "PREVENTIVE", "AMELIORATION", "TRAITEMENT_RISQUE", "RECOMMANDATION"]
ORIGINES = ["CONSTAT", "RISQUE", "DECISION", "EVENEMENT", "EXIGENCE", "REVUE"]


def generer_historique_actions(n: int = 1500, seed: int = 7) -> pd.DataFrame:
    """Actions clôturées. Le retard (> 30 jours après l'échéance) dépend, avec bruit, de facteurs plausibles."""
    rng = np.random.default_rng(seed)
    type_action = rng.choice(TYPES_ACTION, size=n)
    origine = rng.choice(ORIGINES, size=n)
    priorite = rng.choice(["BASSE", "MOYENNE", "HAUTE"], size=n, p=[0.25, 0.5, 0.25])
    duree = rng.integers(15, 365, size=n)
    charge = rng.poisson(4, size=n)  # actions ouvertes du même responsable
    relances = rng.poisson(1.0, size=n)
    ecart = np.clip(rng.normal(0.1, 0.35, size=n), -0.6, 1.2)  # temps écoulé - avancement, observé en cours d'action
    risque_type = {"CORRECTIVE": 0.0, "PREVENTIVE": 0.2, "AMELIORATION": 0.5, "TRAITEMENT_RISQUE": 0.3, "RECOMMANDATION": 0.6}
    risque_origine = {"CONSTAT": 0.3, "RISQUE": 0.1, "DECISION": 0.2, "EVENEMENT": -0.3, "EXIGENCE": 0.2, "REVUE": 0.4}
    risque_prio = {"BASSE": 0.4, "MOYENNE": 0.0, "HAUTE": -0.4}
    logit = (-2.4 + 0.003 * duree + 0.22 * charge + 0.45 * relances + 1.8 * ecart
             + np.vectorize(risque_type.get)(type_action) + np.vectorize(risque_origine.get)(origine)
             + np.vectorize(risque_prio.get)(priorite) + rng.normal(0, 0.35, size=n))
    retard = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    return pd.DataFrame({"type_action": type_action, "origine": origine, "priorite": priorite, "duree_prevue_jours": duree,
                         "charge_responsable": charge, "nb_relances": relances, "ecart_temps_avancement": ecart,
                         "retard": retard})
