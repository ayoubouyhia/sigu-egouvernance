import { useState } from "react";
import { api, jour, pct, peut } from "../api.js";
import Heatmap from "../components/Heatmap.jsx";
import { Badge, Etat, Export, Formulaire, Page, Tableau, dans, useApi } from "../ui.jsx";

export default function Risques() {
  const { data, loading, error, reload } = useApi("/risques");
  const procs = useApi("/processus");
  const [cellule, setCellule] = useState(null);
  const [form, setForm] = useState(null);
  const [msg, setMsg] = useState(null);
  if (!data) return <Etat loading={loading} error={error} />;
  const cases = Object.values(data.filter((r) => r.statut === "ACTIF").reduce((acc, r) => {
    const k = `${r.probabilite}-${r.impact}`;
    acc[k] = acc[k] || { probabilite: r.probabilite, impact: r.impact, nombre: 0 };
    acc[k].nombre += 1;
    return acc;
  }, {}));
  const lignes = data.filter((r) => !cellule || (r.probabilite === cellule.p && r.impact === cellule.i))
    .sort((a, b) => b.criticite_brute - a.criticite_brute);
  const optsProc = (procs.data || []).map((p) => ({ value: p.id, label: `${p.code} · ${p.nom}` }));

  return (
    <Page titre="Gestion des risques" lead="Identification, cotation probabilité × impact, maîtrise par les contrôles et plans de traitement."
      outils={<><Export objet="risques" />{peut("risques", "CREER") && <button className="btn small" onClick={() => setForm("nouveau")}>Nouveau risque</button>}</>}>
      <div className="grid split">
        <div className="card"><h2>Matrice des risques bruts</h2><Heatmap cases={cases} onClic={setCellule} selection={cellule} />
          {cellule && <button className="btn ghost small" onClick={() => setCellule(null)}>Afficher tous les risques</button>}</div>
        <div className="card">
          <h2>Registre des risques {cellule && `(P ${cellule.p} × I ${cellule.i})`}</h2>
          {msg && <p className="muted">{msg}</p>}
          <Tableau lignes={lignes} colonnes={[
            { titre: "Risque", rendu: (r) => <><strong>{r.libelle}</strong><div className="muted">{r.code} · {r.processus_code} · {r.categorie}</div></> },
            { titre: "Brut", rendu: (r) => <Badge v={r.niveau_brut} label={`${r.criticite_brute} · ${r.niveau_brut.toLowerCase()}`} /> },
            { titre: "Maîtrise", num: true, rendu: (r) => pct(r.maitrise) },
            { titre: "Résiduel", rendu: (r) => <Badge v={r.niveau_residuel} label={`${r.criticite_residuelle}`} /> },
            { titre: "Évalué le", rendu: (r) => jour(r.date_evaluation) },
            { titre: "", rendu: (r) => peut("risques", "MODIFIER") && <div className="row" style={{ gap: 6, flexWrap: "nowrap" }}>
              <button className="btn ghost small" onClick={() => setForm({ ...r, mode: "eval" })}>Réévaluer</button>
              <button className="btn ghost small" onClick={() => setForm({ ...r, mode: "plan" })}>Plan de traitement</button></div> },
          ]} />
          <p className="muted">Criticité résiduelle = brute × (1 − 0,6 × maîtrise). La maîtrise vient du dernier test de chaque contrôle rattaché.</p>
        </div>
      </div>
      {form === "nouveau" && <Formulaire titre="Nouveau risque" onClose={() => setForm(null)} onSubmit={(v) => api("/risques", { method: "POST", body: v }).then(reload)} champs={[
        { nom: "code", label: "Code", requis: true, pattern: "[A-Z0-9-]{2,16}", aide: "Ex. RSK-19 (unique)" },
        { nom: "libelle", label: "Libellé", requis: true, min: 5, max: 240 },
        { nom: "categorie", label: "Catégorie", type: "select", requis: true, options: ["STRATEGIQUE", "OPERATIONNEL", "CONFORMITE", "FINANCIER", "SI", "REPUTATION"] },
        { nom: "processus_id", label: "Processus", type: "select", requis: true, transform: Number, options: optsProc },
        { nom: "probabilite", label: "Probabilité (1 à 5)", type: "number", min: 1, max: 5, requis: true, aide: "1 rare … 5 quasi certain" },
        { nom: "impact", label: "Impact (1 à 5)", type: "number", min: 1, max: 5, requis: true, aide: "1 négligeable … 5 majeur" },
        { nom: "proprietaire", label: "Propriétaire", requis: true },
        { nom: "causes", label: "Causes", type: "textarea" }, { nom: "consequences", label: "Conséquences", type: "textarea" },
      ]} />}
      {form?.mode === "eval" && <Formulaire titre={`Réévaluer ${form.code}`} initial={form} onClose={() => setForm(null)}
        onSubmit={(v) => api(`/risques/${form.id}`, { method: "PATCH", body: { ...v, date_evaluation: new Date().toISOString().slice(0, 10) } }).then(reload)} champs={[
          { nom: "probabilite", label: "Probabilité (1 à 5)", type: "number", min: 1, max: 5, requis: true },
          { nom: "impact", label: "Impact (1 à 5)", type: "number", min: 1, max: 5, requis: true },
          { nom: "strategie", label: "Stratégie", type: "select", requis: true, options: ["REDUIRE", "ACCEPTER", "TRANSFERER", "EVITER"].map((x) => ({ value: x, label: x.toLowerCase() })) },
        ]} />}
      {form?.mode === "plan" && <Formulaire titre={`Plan de traitement · ${form.code}`} onClose={() => setForm(null)}
        onSubmit={(v) => api(`/risques/${form.id}/plan-traitement`, { method: "POST", body: v }).then((r) => setMsg(`Action ${r.code} créée dans les plans d'action.`))} champs={[
          { nom: "libelle", label: "Action de traitement", type: "textarea", requis: true, min: 5 },
          { nom: "responsable", label: "Responsable", requis: true, defaut: form.proprietaire },
          { nom: "echeance", label: "Échéance", type: "date", requis: true, defaut: dans(90), min: dans(0) },
          { nom: "priorite", label: "Priorité", type: "select", requis: true, defaut: form.niveau_brut === "CRITIQUE" ? "HAUTE" : "MOYENNE", options: ["BASSE", "MOYENNE", "HAUTE"] },
        ]} />}
    </Page>
  );
}
