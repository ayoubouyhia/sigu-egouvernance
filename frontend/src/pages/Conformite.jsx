import { useState } from "react";
import { api, jour, pct, peut } from "../api.js";
import { Badge, Etat, Export, Formulaire, Page, Tableau, dans, useApi } from "../ui.jsx";

export default function Conformite() {
  const ex = useApi("/exigences");
  const syn = useApi("/conformite/synthese");
  const [ref, setRef] = useState("");
  const [form, setForm] = useState(null);
  const [imp, setImp] = useState(null);
  if (!ex.data || !syn.data) return <Etat {...(ex.data ? syn : ex)} />;
  const recharger = () => { ex.reload(); syn.reload(); };
  async function importer(e) {
    const f = e.target.files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append("fichier", f);
    try { const r = await api("/import/exigences", { method: "POST", form: fd }); setImp(`${r.ajoutees} exigence(s) ajoutée(s), ${r.doublons_ignores} doublon(s) ignoré(s)${r.erreurs.length ? `, ${r.erreurs.length} ligne(s) en erreur` : ""}.`); recharger(); }
    catch (e2) { setImp(e2.message); }
    e.target.value = "";
  }
  return (
    <Page titre="Gestion de la conformité" lead="Référentiel juridique et normatif commun, évaluation du niveau de conformité et suivi des écarts."
      outils={<>
        <Export objet="exigences" />
        {peut("conformite", "CREER") && <label className="btn ghost small" style={{ margin: 0 }} title="CSV ; colonnes referentiel;reference;libelle">Importer (CSV)<input type="file" accept=".csv" onChange={importer} hidden /></label>}
      </>}>
      {imp && <p className="muted">{imp}</p>}
      <div className="card">
        <h2>Taux de conformité par référentiel</h2>
        {syn.data.map((s) => (
          <div key={s.referentiel} className="dir-bar" style={{ gridTemplateColumns: "minmax(120px, 260px) minmax(60px,1fr) 150px", cursor: "pointer" }}
            onClick={() => setRef(ref === s.referentiel ? "" : s.referentiel)} title="Filtrer la liste">
            <span style={{ fontWeight: ref === s.referentiel ? 700 : 400 }}>{s.referentiel}</span>
            <div className="bar"><span style={{ width: `${(s.taux || 0) * 100}%` }} /></div>
            <span><strong>{pct(s.taux)}</strong> <span className="muted">· {s.NON_CONFORME} NC, {s.PARTIEL} partiel(s)</span></span>
          </div>
        ))}
        <p className="muted">Taux = (conformes + 0,5 × partiels) / exigences évaluées.</p>
      </div>
      <div className="card mt">
        <h2>Exigences {ref && `· ${ref}`}</h2>
        <Tableau lignes={ex.data.filter((e) => !ref || e.referentiel === ref)} colonnes={[
          { titre: "Référentiel", rendu: (e) => <><strong>{e.reference}</strong><div className="muted">{e.referentiel}</div></> },
          { titre: "Exigence", cle: "libelle" }, { titre: "Processus", cle: "processus_code" },
          { titre: "Statut", rendu: (e) => <Badge v={e.statut} /> }, { titre: "Évaluée le", rendu: (e) => jour(e.date_evaluation) },
          { titre: "", rendu: (e) => peut("conformite", "VALIDER") && <button className="btn ghost small" onClick={() => setForm(e)}>Évaluer</button> },
        ]} />
      </div>
      {form && <Formulaire titre={`Évaluer ${form.referentiel} · ${form.reference}`} onClose={() => setForm(null)}
        onSubmit={(v) => api(`/exigences/${form.id}/evaluer`, { method: "POST", body: { statut: v.statut, preuve: v.preuve,
          ecart: v.statut !== "CONFORME" ? { libelle: v.action, responsable: v.responsable, echeance: v.echeance, priorite: "HAUTE" } : null } }).then(recharger)} champs={[
          { nom: "statut", label: "Niveau de conformité", type: "select", requis: true, options: ["CONFORME", "PARTIEL", "NON_CONFORME"] },
          { nom: "preuve", label: "Preuves examinées", type: "textarea", requis: true, min: 5 },
          { nom: "action", label: "Action de mise en conformité (si écart)", type: "textarea", aide: "Obligatoire si partiel ou non conforme" },
          { nom: "responsable", label: "Responsable (si écart)" },
          { nom: "echeance", label: "Échéance (si écart)", type: "date", defaut: dans(90), min: dans(0) },
        ]} />}
    </Page>
  );
}
