import { useState } from "react";
import { api, pct, peut } from "../api.js";
import { Badge, Etat, Export, Formulaire, Page, Tableau, dans, useApi } from "../ui.jsx";

const FILTRES = [["A_QUALIFIER", "À qualifier (IA peu sûre)"], ["DECLARE", "Déclarés"], ["EN_TRAITEMENT", "En traitement"], ["CLOTURE", "Clôturés"], ["", "Tous"]];

export default function Evenements() {
  const [statut, setStatut] = useState("A_QUALIFIER");
  const [type, setType] = useState("");
  const liste = useApi(`/evenements?${statut ? `statut=${statut}&` : ""}${type ? `type=${type}` : ""}`, [statut, type]);
  const procs = useApi("/processus");
  const [form, setForm] = useState(null);
  const optsProc = (procs.data || []).map((p) => ({ value: p.id, label: `${p.code} · ${p.nom}` }));
  return (
    <Page titre="Incidents, réclamations et non-conformités" lead={`Chaque déclaration est affectée par l'IA au processus concerné. Sous ${pct(0.55)} de confiance, un agent qualifie.`}
      outils={<><Export objet="evenements" />{peut("evenements", "CREER") && <button className="btn small" onClick={() => setForm("nouveau")}>Déclarer</button>}</>}>
      <div className="card">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div className="tabs">{FILTRES.map(([v, l]) => <button key={v} className={statut === v ? "on" : ""} onClick={() => setStatut(v)}>{l}</button>)}</div>
          <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Type">
            <option value="">Tous types</option><option value="INCIDENT">Incidents</option><option value="RECLAMATION">Réclamations</option><option value="NON_CONFORMITE">Non-conformités</option>
          </select>
        </div>
        {!liste.data ? <Etat {...liste} /> : <Tableau lignes={liste.data} colonnes={[
          { titre: "Événement", rendu: (e) => <div style={{ maxWidth: 420 }}>{e.texte}<div className="muted">{e.reference} · {e.date_declaration.slice(0, 16).replace("T", " ")} · {e.declarant}</div></div> },
          { titre: "Type", rendu: (e) => <><Badge v={e.type} /><div className="muted">{e.origine.toLowerCase()}</div></> },
          { titre: "Processus (IA)", rendu: (e) => <>{e.processus_predit_code} <span className="muted">{pct(e.confiance)}</span></> },
          { titre: "Processus retenu", rendu: (e) => e.processus_code || <span className="muted">à affecter</span> },
          { titre: "Gravité", rendu: (e) => <Badge v={e.gravite} /> },
          { titre: "Statut", rendu: (e) => <Badge v={e.statut} /> },
          { titre: "", rendu: (e) => peut("evenements", "MODIFIER") && e.statut !== "CLOTURE" && <button className="btn ghost small" onClick={() => setForm(e)}>Traiter</button> },
        ]} />}
      </div>
      {form === "nouveau" && <Formulaire titre="Déclarer un événement" onClose={() => setForm(null)} onSubmit={(v) => api("/evenements", { method: "POST", body: v }).then(liste.reload)} champs={[
        { nom: "type", label: "Type", type: "select", requis: true, options: ["INCIDENT", "RECLAMATION", "NON_CONFORMITE"] },
        { nom: "origine", label: "Origine", type: "select", requis: true, defaut: "INTERNE", options: ["INTERNE", "INVESTISSEUR", "PARTENAIRE", "AUDIT"] },
        { nom: "texte", label: "Description", type: "textarea", requis: true, min: 15, aide: "Français, arabe ou darija : le processus est proposé automatiquement" },
      ]} />}
      {form && form !== "nouveau" && <Formulaire titre={`Traiter ${form.reference}`} onClose={() => setForm(null)}
        initial={{ processus_id: form.processus_id || form.processus_predit_id || "", gravite: form.gravite, analyse_causes: form.analyse_causes }}
        onSubmit={(v) => api(`/evenements/${form.id}`, { method: "PATCH", body: { processus_id: v.processus_id, gravite: v.gravite,
          analyse_causes: v.analyse_causes, statut: v.statut,
          action: v.action ? { libelle: v.action, responsable: v.responsable, echeance: v.echeance, processus_id: v.processus_id } : null } }).then(liste.reload)} champs={[
          { nom: "processus_id", label: "Processus concerné", type: "select", requis: true, transform: Number, options: optsProc, aide: "Pré-rempli avec la proposition de l'IA" },
          { nom: "gravite", label: "Gravité", type: "select", requis: true, options: ["MINEURE", "MAJEURE", "CRITIQUE"] },
          { nom: "analyse_causes", label: "Analyse des causes", type: "textarea" },
          { nom: "action", label: "Action corrective (facultatif)", type: "textarea" },
          { nom: "responsable", label: "Responsable de l'action" },
          { nom: "echeance", label: "Échéance", type: "date", defaut: dans(30), min: dans(0) },
          { nom: "statut", label: "Statut", type: "select", options: [{ value: "EN_TRAITEMENT", label: "En traitement" }, { value: "CLOTURE", label: "Clôturé" }] },
        ]} />}
    </Page>
  );
}
