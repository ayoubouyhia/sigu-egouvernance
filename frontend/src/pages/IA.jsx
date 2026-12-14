import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmt, pct, peut } from "../api.js";
import { Badge, Etat, Tip, mois, useApi } from "../ui.jsx";

function Metriques({ m }) {
  return Object.entries(m).map(([k, v]) => (
    <div key={k} className="row" style={{ justifyContent: "space-between", fontSize: 13, padding: "2px 0" }}>
      <span className="muted">{k}</span>
      <strong>{typeof v === "object" ? Object.entries(v).map(([a, b]) => `${a} ${fmt(b, 2)}`).join(" · ") : typeof v === "number" ? fmt(v, 3) : v}</strong>
    </div>
  ));
}

function BacASable() {
  const [t, setT] = useState("dossier dyali wa9ef hadi 3 chhour, la commission ma jawbatch");
  const [r, setR] = useState(null);
  return (
    <div className="card">
      <h2>Bac à sable : affectation d'un événement à un processus</h2>
      <textarea value={t} onChange={(e) => setT(e.target.value)} aria-label="Texte à classer" />
      <button className="btn small mt" onClick={() => api("/ia/classer", { method: "POST", body: { texte: t } }).then(setR)}>Classer</button>
      {r && (
        <div className="mt">
          {r.top3.map((c) => (
            <div key={c.processus} className="dir-bar"><span>{c.processus} · {c.nom}</span>
              <div className="bar"><span style={{ width: `${c.proba * 100}%` }} /></div><strong>{pct(c.proba)}</strong></div>
          ))}
          <p className="muted">Gravité détectée : <Badge v={r.gravite} /></p>
        </div>
      )}
    </div>
  );
}

export default function IA() {
  const admin = peut("administration", "SUPPRIMER");
  const modeles = useApi("/ia/modeles");
  const mon = useApi("/ia/monitoring");
  const anomalies = useApi("/ia/anomalies");
  
  const [entrainement, setEntrainement] = useState(false);

  async function reentrainer() {
    setEntrainement(true);
    try { await api("/ia/reentrainer", { method: "POST" }); modeles.reload(); anomalies.reload(); }
    finally { setEntrainement(false); }
  }
  const qualifier = (id, statut) => api(`/ia/anomalies/${id}`, { method: "PATCH", body: { statut } }).then(() => anomalies.reload());
  const m = mon.data;

  return (
    <>
      <h1>IA et MLOps</h1>
      <p className="lead">Registre des modèles, surveillance en production et anomalies à qualifier. Le journal d'audit est dans Administration.</p>

      {!m ? <Etat {...mon} /> : (
        <div className="grid g4">
          <div className="card"><div className="stat-label">Prédictions (30 j)</div><div className="stat-value">{m.volume_predictions}</div>
            <div className="stat-note">Affectation des événements</div></div>
          <div className="card"><div className="stat-label">Confiance moyenne</div><div className="stat-value">{pct(m.confiance_moyenne)}</div>
            <div className="stat-note">{pct(m.taux_faible_confiance)} sous le seuil de {pct(m.seuil_confiance)}</div></div>
          <div className="card"><div className="stat-label">Exactitude terrain</div><div className="stat-value">{pct(m.exactitude_terrain)}</div>
            <div className="stat-note">{m.nb_validations_humaines ? `Sur ${m.nb_validations_humaines} qualification(s) faites par les agents` : "Aucune validation humaine pour l'instant"}</div></div>
          <div className="card"><div className="stat-label">Dérive des données (PSI)</div><div className="stat-value">{fmt(m.psi_distribution, 3)}</div>
            <Badge v={m.etat_derive} /></div>
        </div>
      )}

      <div className="grid g2 mt">
        {m && (
          <div className="card">
            <h2>Répartition des catégories : entraînement et production</h2>
            <div className="row muted" style={{ gap: 16, marginBottom: 6 }}>
              <span className="row" style={{ gap: 6 }}><i style={{ width: 10, height: 10, background: "var(--s1)", borderRadius: 2 }} />Référence (entraînement)</span>
              <span className="row" style={{ gap: 6 }}><i style={{ width: 10, height: 10, background: "var(--s2)", borderRadius: 2 }} />Observée (30 j)</span>
            </div>
            <div style={{ height: 280 }}>
              <ResponsiveContainer>
                <BarChart data={m.distribution} layout="vertical" margin={{ left: 10, right: 16 }} barGap={2}>
                  <CartesianGrid stroke="var(--grid)" horizontal={false} />
                  <XAxis type="number" tickFormatter={(v) => pct(v)} tick={{ fill: "var(--muted)", fontSize: 11 }} stroke="var(--axis)" />
                  <YAxis type="category" dataKey="categorie" width={150} tick={{ fill: "var(--ink-2)", fontSize: 11 }} stroke="var(--axis)" />
                  <Tooltip cursor={{ fill: "var(--grid)", opacity: .5 }} content={<Tip rows={(p) => p.map((x) => [x.name, pct(x.value, 1), x.color])} />} />
                  <Bar name="Référence" dataKey="reference" fill="var(--s1)" radius={[0, 4, 4, 0]} barSize={9} isAnimationActive={false} />
                  <Bar name="Observée" dataKey="observee" fill="var(--s2)" radius={[0, 4, 4, 0]} barSize={9} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <p className="muted">PSI &lt; 0,10 stable · 0,10 à 0,25 à surveiller · &gt; 0,25 dérive, réentraînement à planifier.</p>
          </div>
        )}
        <BacASable />
      </div>

      <div className="card mt">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 style={{ margin: 0 }}>Registre des modèles (gouvernance de l'IA)</h2>
          {admin && <button className="btn small" disabled={entrainement} onClick={reentrainer}>
            {entrainement ? "Réentraînement…" : "Réentraîner et redéployer"}</button>}
        </div>
        {!modeles.data ? <Etat {...modeles} /> : (
          <div className="grid g2 mt">
            {modeles.data.map((x) => (
              <div key={x.nom} className="card" style={{ padding: 14 }}>
                <div className="row" style={{ justifyContent: "space-between" }}><strong>{x.nom}</strong><span className="muted">{x.version}</span></div>
                <p style={{ fontSize: 13, margin: "6px 0" }}>{x.usage}</p>
                <p className="muted" style={{ margin: "0 0 6px" }}>{x.algorithme} · {x.donnees}</p>
                <Metriques m={x.metriques} />
                <p className="muted" style={{ marginBottom: 0 }}>Risque IA : {x.niveau_risque} · {x.proprietaire} · {x.supervision_humaine}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="card mt">
        <h2>Anomalies détectées sur les indicateurs</h2>
        {!anomalies.data ? <Etat {...anomalies} /> : (
          <div className="table-wrap"><table>
            <thead><tr><th>Indicateur</th><th>Mois</th><th className="num">Valeur</th><th className="num">Attendu</th><th className="num">Score</th><th>Statut</th><th></th></tr></thead>
            <tbody>{anomalies.data.map((a) => (
              <tr key={a.id}>
                <td>{a.indicateur}<div className="muted">{a.explication}</div></td>
                <td>{mois(a.periode)}</td><td className="num">{fmt(a.valeur)}</td><td className="num">{fmt(a.attendu)}</td>
                <td className="num">{fmt(a.score)}</td><td><Badge v={a.statut} /></td>
                <td>{peut("indicateurs", "VALIDER") && a.statut === "NOUVELLE" && (
                  <div className="row" style={{ gap: 6, flexWrap: "nowrap" }}>
                    <button className="btn small" onClick={() => qualifier(a.id, "CONFIRMEE")}>Confirmer</button>
                    <button className="btn small ghost" onClick={() => qualifier(a.id, "FAUX_POSITIF")}>Faux positif</button>
                  </div>)}</td>
              </tr>))}</tbody>
          </table></div>
        )}
      </div>

    </>
  );
}
