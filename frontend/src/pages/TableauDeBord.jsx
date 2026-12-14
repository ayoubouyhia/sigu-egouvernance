import { useNavigate } from "react-router-dom";
import { Line, LineChart, ResponsiveContainer } from "recharts";
import { fmt, jour, pct } from "../api.js";
import Heatmap from "../components/Heatmap.jsx";
import { Badge, Etat, LIBELLES, Page, Stat, useApi } from "../ui.jsx";

function CarteIndicateur({ k, onClick }) {
  return (
    <div className="card kpi-card" style={{ padding: 12 }} onClick={onClick} title="Historique et prévision">
      <div className="kpi-name">{k.nom}</div>
      <div className="kpi-val">{fmt(k.valeur)} <small>{k.unite} · cible {fmt(k.cible)}</small></div>
      <div style={{ height: 32, margin: "4px 0" }}><ResponsiveContainer><LineChart data={k.tendance.map((v, i) => ({ i, v }))}>
        <Line dataKey="v" stroke="var(--s1)" strokeWidth={2} dot={false} isAnimationActive={false} /></LineChart></ResponsiveContainer></div>
      <div className="row" style={{ justifyContent: "space-between" }}><Badge v={k.statut} /><span className="muted">{k.processus_code}{k.objectif_qualite ? " · objectif qualité" : ""}</span></div>
    </div>
  );
}

export default function TableauDeBord() {
  const { data: d, loading, error } = useApi("/tableau-de-bord");
  const nav = useNavigate();
  if (!d) return <Etat loading={loading} error={error} />;
  const { grc, smq, actions, evenements } = d;
  return (
    <Page titre="Tableau de bord consolidé" lead="Vue d'ensemble des volets GRC et SMQ, alimentée par les référentiels communs de la plateforme.">
      <h2 className="mt">Volet Gouvernance, Risques et Conformité</h2>
      <div className="grid g4">
        <Stat label="Risques actifs" value={grc.risques_actifs} alerte={grc.risques_critiques_sans_plan > 0}
          note={`${grc.risques_par_niveau.CRITIQUE || 0} critique(s) · ${grc.risques_critiques_sans_plan} sans plan de traitement`} />
        <Stat label="Contrôles internes efficaces" value={pct(grc.taux_controles_efficaces)} alerte={grc.controles_en_retard_de_test > 0}
          note={`${grc.controles} contrôles · ${grc.controles_en_retard_de_test} test(s) en retard`} />
        <Stat label="Recommandations d'audit mises en œuvre" value={pct(grc.taux_realisation_recommandations)}
          note={`${grc.audits_en_cours} audit(s) en cours · ${grc.audits_planifies} planifié(s)`} />
        <Stat label="Conformité réglementaire" value={pct(grc.taux_conformite_reglementaire)} note="Exigences évaluées, partiel = 0,5" />
      </div>
      <h2 className="mt">Volet Système de Management de la Qualité</h2>
      <div className="grid g4">
        <Stat label="Conformité ISO 9001:2015" value={pct(smq.taux_conformite_iso9001)} note={`Dernière revue de direction : ${jour(smq.derniere_revue_direction)}`} />
        <Stat label="Objectifs qualité atteints" value={`${smq.objectifs_qualite_atteints} / ${smq.objectifs_qualite}`} />
        <Stat label="Non-conformités ouvertes" value={smq.nc_ouvertes} note={`Actions correctives efficaces : ${pct(smq.efficacite_actions_correctives)}`} />
        <Stat label="Procédures publiées" value={smq.procedures_publiees} alerte={smq.procedures_a_revoir > 0} note={`${smq.procedures_a_revoir} à revoir (date de revue dépassée)`} />
      </div>
      <div className="grid split mt">
        <div className="card"><h2>Cartographie des risques bruts</h2><Heatmap cases={grc.matrice} onClic={() => nav("/risques")} /></div>
        <div className="card">
          <h2>Plans d'action et événements</h2>
          <div className="grid g3" style={{ gridTemplateColumns: "repeat(3, minmax(0,1fr))" }}>
            <div><div className="stat-label">Actions ouvertes</div><div className="stat-value">{actions.ouvertes}</div><span className="muted">{actions.a_valider} à valider</span></div>
            <div><div className="stat-label">En retard</div><div className="stat-value">{actions.en_retard}</div><Badge v="EN_RETARD" label={`${actions.risque_retard_eleve} à risque élevé (IA)`} /></div>
            <div><div className="stat-label">Événements ouverts</div><div className="stat-value">{evenements.ouverts}</div><span className="muted">{evenements.a_qualifier} à qualifier</span></div>
          </div>
          <h2 className="mt">Actions ouvertes par origine</h2>
          {Object.entries(actions.par_origine).sort((a, b) => b[1] - a[1]).map(([o, n]) => (
            <div key={o} className="dir-bar"><span>{LIBELLES[o]}</span><div className="bar"><span style={{ width: `${n / actions.ouvertes * 100}%` }} /></div><strong>{n}</strong></div>
          ))}
          <p className="muted">Délai moyen de clôture des événements : {fmt(evenements.delai_moyen_cloture_jours)} jours · {d.anomalies_ouvertes} anomalie(s) d'indicateur à qualifier.</p>
        </div>
      </div>
      <h2 className="mt">Indicateurs et objectifs qualité</h2>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 12 }}>
        {d.indicateurs.map((k) => <CarteIndicateur key={k.id} k={k} onClick={() => nav(`/indicateurs/${k.id}`)} />)}
      </div>
    </Page>
  );
}
