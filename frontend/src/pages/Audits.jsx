import { useState } from "react";
import { api, jour, peut } from "../api.js";
import { Badge, Etat, Formulaire, Page, Tableau, dans, useApi } from "../ui.jsx";

export default function Audits() {
  const { data, loading, error, reload } = useApi("/audits");
  const procs = useApi("/processus");
  const [sel, setSel] = useState(null);
  const [form, setForm] = useState(null);
  const [msg, setMsg] = useState(null);
  if (!data) return <Etat loading={loading} error={error} />;
  const a = data.find((x) => x.id === sel);
  return (
    <Page titre="Gestion des audits" lead="Plan et missions d'audit interne, externe et qualité ; constats et recommandations reliés aux plans d'action."
      outils={peut("audits", "CREER") && <button className="btn small" onClick={() => setForm("mission")}>Planifier une mission</button>}>
      <div className="grid" style={{ gridTemplateColumns: a ? "minmax(0,1.2fr) minmax(0,1fr)" : "1fr" }}>
        <div className="card"><Tableau lignes={data} onClic={(x) => setSel(x.id)} colonnes={[
          { titre: "Mission", rendu: (x) => <><strong>{x.titre}</strong><div className="muted">{x.reference} · {x.auditeur}</div></> },
          { titre: "Type", rendu: (x) => <Badge v={x.type} /> },
          { titre: "Processus", cle: "processus_code" },
          { titre: "Période", rendu: (x) => `${jour(x.date_debut)} → ${jour(x.date_fin)}` },
          { titre: "Statut", rendu: (x) => <Badge v={x.statut} /> },
          { titre: "NC", num: true, cle: "nb_nc" },
        ]} /></div>
        {a && (
          <div className="card sticky">
            <h2>{a.reference} · {a.titre}</h2>
            <p className="muted">{a.perimetre}</p>
            {peut("audits", "MODIFIER") && a.statut !== "CLOTURE" && <div className="row">
              {["EN_COURS", "RAPPORT", "CLOTURE"].map((s) => <button key={s} className="btn ghost small" disabled={a.statut === s}
                onClick={() => api(`/audits/${a.id}`, { method: "PATCH", body: { statut: s } }).then(reload)}>Passer à « {s.toLowerCase().replace("_", " ")} »</button>)}
            </div>}
            <h2 className="mt">Constats</h2>
            {msg && <p className="muted">{msg}</p>}
            <Tableau lignes={a.constats} vide="Aucun constat pour l'instant." colonnes={[
              { titre: "Type", rendu: (c) => <Badge v={c.type} /> }, { titre: "Description", cle: "description" },
              { titre: "", rendu: (c) => peut("audits", "CREER") && c.type !== "POINT_FORT" && <button className="btn ghost small" onClick={() => setForm({ constat: c })}>Recommandation</button> },
            ]} />
            {peut("audits", "CREER") && <button className="btn small mt" onClick={() => setForm({ audit: a })}>Ajouter un constat</button>}
            <p className="muted">Une non-conformité d'audit est aussi enregistrée dans le registre des non-conformités (sans double saisie).</p>
          </div>
        )}
      </div>
      {form === "mission" && <Formulaire titre="Planifier une mission d'audit" onClose={() => setForm(null)} onSubmit={(v) => api("/audits", { method: "POST", body: v }).then(reload)} champs={[
        { nom: "reference", label: "Référence", requis: true, pattern: "[A-Z0-9-]{3,20}", aide: "Ex. AUD-2026-06" },
        { nom: "titre", label: "Intitulé", requis: true, min: 5 },
        { nom: "type", label: "Type", type: "select", requis: true, options: ["INTERNE", "EXTERNE", "QUALITE"] },
        { nom: "processus_id", label: "Processus audité", type: "select", transform: Number, options: (procs.data || []).map((p) => ({ value: p.id, label: `${p.code} · ${p.nom}` })) },
        { nom: "auditeur", label: "Auditeur ou cabinet", requis: true },
        { nom: "date_debut", label: "Début", type: "date", requis: true, defaut: dans(14) },
        { nom: "date_fin", label: "Fin", type: "date", requis: true, defaut: dans(24) },
        { nom: "perimetre", label: "Périmètre et objectifs", type: "textarea" },
      ]} />}
      {form?.audit && <Formulaire titre={`Constat · ${form.audit.reference}`} onClose={() => setForm(null)}
        onSubmit={(v) => api(`/audits/${form.audit.id}/constats`, { method: "POST", body: v }).then(reload)} champs={[
          { nom: "type", label: "Type", type: "select", requis: true, options: ["NC_MAJEURE", "NC_MINEURE", "OBSERVATION", "POINT_FORT"] },
          { nom: "description", label: "Description factuelle", type: "textarea", requis: true, min: 10 },
        ]} />}
      {form?.constat && <Formulaire titre="Recommandation" onClose={() => setForm(null)}
        onSubmit={(v) => api(`/constats/${form.constat.id}/recommandation`, { method: "POST", body: v }).then((r) => setMsg(`Action ${r.code} créée dans les plans d'action.`))} champs={[
          { nom: "libelle", label: "Recommandation", type: "textarea", requis: true, min: 5 },
          { nom: "responsable", label: "Responsable de la mise en œuvre", requis: true },
          { nom: "echeance", label: "Échéance", type: "date", requis: true, defaut: dans(90), min: dans(0) },
          { nom: "priorite", label: "Priorité", type: "select", requis: true, defaut: form.constat.type === "NC_MAJEURE" ? "HAUTE" : "MOYENNE", options: ["BASSE", "MOYENNE", "HAUTE"] },
        ]} />}
    </Page>
  );
}
