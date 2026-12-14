import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, fmt, jour } from "../api.js";
import { Badge, Etat, Page, Tableau, useApi } from "../ui.jsx";

export default function Qualite() {
  const iso = useApi("/qualite/iso9001");
  const ind = useApi("/indicateurs");
  const [revue, setRevue] = useState(null);
  const [err, setErr] = useState(null);
  const nav = useNavigate();
  if (!iso.data) return <Etat {...iso} />;
  const objectifs = (ind.data || []).filter((k) => k.objectif_qualite);
  return (
    <Page titre="Système de management de la qualité (ISO 9001:2015)" lead="Exigences de la norme, objectifs qualité, et préparation automatique de la revue de direction."
      outils={<button className="btn small" onClick={() => api("/qualite/revue-direction").then(setRevue).catch((e) => setErr(e.message))}>Préparer la revue de direction</button>}>
      {err && <p className="error">{err}</p>}
      {revue && (
        <div className="card">
          <div className="row no-print" style={{ justifyContent: "space-between" }}>
            <h2 style={{ margin: 0 }}>Éléments d'entrée de la revue de direction</h2>
            <div className="row"><button className="btn ghost small" onClick={() => window.print()}>Imprimer / PDF</button><button className="btn ghost small" onClick={() => setRevue(null)}>Fermer</button></div>
          </div>
          <p className="muted">Période du {jour(revue.periode.depuis)} au {jour(revue.periode.jusqu_au)} · compilés automatiquement depuis les référentiels de la plateforme (ISO 9001 § 9.3.2).</p>
          {revue.sections.map((s) => (
            <div key={s.ref} className="section-revue"><h3>{s.ref} · {s.titre}</h3><ul>{s.faits.map((f, i) => <li key={i}>{f}</li>)}</ul></div>
          ))}
        </div>
      )}
      <div className="card mt">
        <h2>Objectifs qualité</h2>
        <Tableau lignes={objectifs} onClic={(k) => nav(`/indicateurs/${k.id}`)} colonnes={[
          { titre: "Objectif", rendu: (k) => <><strong>{k.nom}</strong><div className="muted">{k.code} · {k.processus_code}</div></> },
          { titre: "Valeur", num: true, rendu: (k) => `${fmt(k.valeur)} ${k.unite}` },
          { titre: "Cible", num: true, rendu: (k) => `${fmt(k.cible)} ${k.unite}` },
          { titre: "Évolution sur un an", num: true, rendu: (k) => `${k.variation_annuelle > 0 ? "+" : ""}${fmt(k.variation_annuelle)}` },
          { titre: "Statut", rendu: (k) => <Badge v={k.statut} /> },
        ]} />
      </div>
      <div className="grid g2 mt">
        {iso.data.map((c) => (
          <div key={c.chapitre} className="card">
            <h2>§ {c.chapitre} · {c.titre} <span className="muted">({c.conformes}/{c.total} conformes)</span></h2>
            {c.exigences.map((e) => (
              <div key={e.id} className="row" style={{ justifyContent: "space-between", fontSize: 13, padding: "4px 0", borderBottom: "1px solid var(--grid)" }}>
                <span><strong>{e.reference}</strong> {e.libelle} <span className="muted">{e.processus_code}</span></span><Badge v={e.statut} />
              </div>
            ))}
          </div>
        ))}
      </div>
    </Page>
  );
}
