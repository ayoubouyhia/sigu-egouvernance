import { useState } from "react";
import { api, jour, peut } from "../api.js";
import { Badge, Etat, Formulaire, Page, Tableau, dans, useApi } from "../ui.jsx";

export default function Gouvernance() {
  const inst = useApi("/instances");
  const reu = useApi("/reunions");
  const procs = useApi("/processus");
  const [sel, setSel] = useState(null);
  const [form, setForm] = useState(null);
  if (!inst.data || !reu.data) return <Etat {...(inst.data ? reu : inst)} />;
  const r = reu.data.find((x) => x.id === sel);
  return (
    <Page titre="Comité d'audit et organes de gouvernance" lead="Instances, réunions, ordres du jour, décisions et actions qui en découlent."
      outils={peut("gouvernance", "CREER") && <button className="btn small" onClick={() => setForm("reunion")}>Planifier une réunion</button>}>
      <div className="grid g4">
        {inst.data.map((i) => (
          <div key={i.id} className="card"><div className="stat-label">{i.periodicite}</div><strong>{i.nom}</strong>
            <div className="muted">Présidence : {i.president}</div>
            <div className="muted">{reu.data.filter((x) => x.instance_id === i.id).length} réunion(s) enregistrée(s)</div></div>
        ))}
      </div>
      <div className="grid mt" style={{ gridTemplateColumns: r ? "minmax(0,1.2fr) minmax(0,1fr)" : "1fr" }}>
        <div className="card"><Tableau lignes={reu.data} onClic={(x) => setSel(x.id)} colonnes={[
          { titre: "Date", rendu: (x) => jour(x.date_reunion) }, { titre: "Instance", cle: "instance" },
          { titre: "Ordre du jour", cle: "ordre_du_jour" }, { titre: "Statut", rendu: (x) => <Badge v={x.statut} /> },
          { titre: "Décisions", num: true, rendu: (x) => x.decisions.length },
        ]} /></div>
        {r && (
          <div className="card sticky">
            <h2>{r.instance} · {jour(r.date_reunion)}</h2>
            <p style={{ fontSize: 14 }}>{r.ordre_du_jour}</p>
            <h2 className="mt">Décisions</h2>
            <Tableau lignes={r.decisions} vide="Aucune décision." colonnes={[{ titre: "Décision", cle: "libelle" }]} />
            <div className="row mt">
              {peut("gouvernance", "CREER") && r.statut !== "PV_VALIDE" && <button className="btn small" onClick={() => setForm({ reunion: r })}>Ajouter une décision</button>}
              {peut("gouvernance", "MODIFIER") && r.statut === "PLANIFIEE" && <button className="btn ghost small" onClick={() => api(`/reunions/${r.id}`, { method: "PATCH", body: { statut: "TENUE" } }).then(reu.reload)}>Marquer tenue</button>}
              {peut("gouvernance", "VALIDER") && r.statut === "TENUE" && <button className="btn ghost small" onClick={() => api(`/reunions/${r.id}`, { method: "PATCH", body: { statut: "PV_VALIDE" } }).then(reu.reload)}>Valider le PV (verrouille)</button>}
            </div>
          </div>
        )}
      </div>
      {form === "reunion" && <Formulaire titre="Planifier une réunion" onClose={() => setForm(null)} onSubmit={(v) => api("/reunions", { method: "POST", body: v }).then(reu.reload)} champs={[
        { nom: "instance_id", label: "Instance", type: "select", requis: true, transform: Number, options: inst.data.map((i) => ({ value: i.id, label: i.nom })) },
        { nom: "date_reunion", label: "Date", type: "date", requis: true, defaut: dans(21) },
        { nom: "ordre_du_jour", label: "Ordre du jour", type: "textarea", requis: true, min: 5 },
      ]} />}
      {form?.reunion && <Formulaire titre="Nouvelle décision" onClose={() => setForm(null)}
        onSubmit={(v) => api(`/reunions/${form.reunion.id}/decisions`, { method: "POST", body: {
          libelle: v.libelle, processus_id: v.processus_id,
          action: v.action ? { libelle: v.action, responsable: v.responsable, echeance: v.echeance, priorite: "MOYENNE" } : null } }).then(reu.reload)} champs={[
          { nom: "libelle", label: "Décision", type: "textarea", requis: true, min: 5 },
          { nom: "action", label: "Action à engager (facultatif)", type: "textarea", aide: "Crée une action suivie dans les plans d'action" },
          { nom: "processus_id", label: "Processus concerné", type: "select", transform: Number, options: (procs.data || []).map((p) => ({ value: p.id, label: `${p.code} · ${p.nom}` })) },
          { nom: "responsable", label: "Responsable" },
          { nom: "echeance", label: "Échéance", type: "date", defaut: dans(60), min: dans(0) },
        ]} />}
    </Page>
  );
}
