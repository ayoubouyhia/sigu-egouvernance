import { useState } from "react";
import { api, jour, peut } from "../api.js";
import { Badge, Etat, Export, Formulaire, Page, Tableau, useApi } from "../ui.jsx";

const BANDES = [["MANAGEMENT", "Processus de management"], ["REALISATION", "Processus de réalisation"], ["SUPPORT", "Processus support"]];
const REL = [["procedures", "procédures"], ["risques", "risques"], ["controles", "contrôles"], ["audits", "audits"],
  ["exigences", "exigences"], ["actions_ouvertes", "actions ouvertes"], ["evenements_ouverts", "événements ouverts"], ["indicateurs", "indicateurs"]];

export default function Processus() {
  const carto = useApi("/cartographie");
  const procs = useApi("/procedures");
  const [sel, setSel] = useState(null);
  const [form, setForm] = useState(null);
  const [histo, setHisto] = useState(null);
  const [err, setErr] = useState(null);
  if (!carto.data) return <Etat {...carto} />;
  const p = carto.data.find((x) => x.id === sel);
  // une ligne par référence : la version de travail si elle existe, sinon la publiée
  const parRef = {};
  for (const d of procs.data || []) {
    if (d.statut === "ARCHIVEE") continue;
    const cur = parRef[d.reference];
    if (!cur || d.version > cur.version) parRef[d.reference] = d;
  }
  const docs = Object.values(parRef).filter((d) => !p || d.processus_id === p.id);
  const agir = (chemin, body) => api(chemin, { method: "POST", body }).then(() => { procs.reload(); carto.reload(); }).catch((e) => setErr(e.message));

  return (
    <Page titre="Cartographie des processus et procédures" lead="Processus, pilotes, interactions et informations documentées versionnées avec circuit de validation."
      outils={<><Export objet="procedures" />{peut("processus", "CREER") && <button className="btn small" onClick={() => setForm("doc")}>Nouvelle procédure</button>}</>}>
      {BANDES.map(([type, titre]) => (
        <div key={type} className="carto-bande">
          <h3>{titre}</h3>
          <div className="carto-proc">
            {carto.data.filter((x) => x.type === type).map((x) => (
              <div key={x.id} className={`proc ${sel === x.id ? "sel" : ""}`} onClick={() => setSel(sel === x.id ? null : x.id)}>
                <div className="code">{x.code}</div><strong style={{ fontSize: 13 }}>{x.nom}</strong>
                <div className="rel"><span>{x.relations.risques} risques</span><span>{x.relations.procedures} procédures</span>
                  <span>{x.relations.actions_ouvertes} actions</span>{x.relations.risques_critiques > 0 && <Badge v="CRITIQUE" label={`${x.relations.risques_critiques} critique(s)`} />}</div>
              </div>
            ))}
          </div>
        </div>
      ))}
      {p && (
        <div className="card mt">
          <h2>{p.code} · {p.nom}</h2>
          <p className="muted">Pilote : {p.pilote || "à désigner"} · {p.entite} · interagit avec {p.interactions.join(", ") || "—"}</p>
          <p style={{ fontSize: 14 }}>{p.finalite}</p>
          <div className="rel" style={{ display: "flex", gap: 16, flexWrap: "wrap", fontSize: 13 }}>
            {REL.map(([k, l]) => <span key={k}><strong>{p.relations[k]}</strong> {l}</span>)}
          </div>
        </div>
      )}
      <div className="card mt">
        <h2>Procédures {p ? `du processus ${p.code}` : "(tous processus)"}</h2>
        {err && <p className="error">{err}</p>}
        <Tableau lignes={docs.sort((a, b) => a.reference.localeCompare(b.reference))} colonnes={[
          { titre: "Référence", rendu: (d) => <strong>{d.reference}</strong> },
          { titre: "Titre", cle: "titre" },
          { titre: "Processus", cle: "processus_code" },
          { titre: "Version", rendu: (d) => `v${d.version}` },
          { titre: "Statut", rendu: (d) => <Badge v={d.statut} /> },
          { titre: "Publiée le", rendu: (d) => jour(d.date_publication) },
          { titre: "Revue", rendu: (d) => d.date_revue && new Date(d.date_revue) < new Date() ? <Badge v="EN_RETARD" label="À revoir" /> : jour(d.date_revue) },
          { titre: "", rendu: (d) => <div className="row" style={{ gap: 6, flexWrap: "nowrap" }}>
            <button className="btn ghost small" onClick={() => api(`/procedures-historique/${d.reference}`).then(setHisto)}>Historique</button>
            {d.statut === "PUBLIEE" && peut("processus", "MODIFIER") && <button className="btn ghost small" onClick={() => setForm(d)}>Nouvelle version</button>}
            {d.statut === "BROUILLON" && peut("processus", "MODIFIER") && <button className="btn small" onClick={() => agir(`/procedures/${d.id}/soumettre`)}>Soumettre</button>}
            {d.statut === "EN_VALIDATION" && peut("processus", "PUBLIER") && <button className="btn small" onClick={() => agir(`/procedures/${d.id}/publier`)}>Approuver et publier</button>}
          </div> },
        ]} />
      </div>
      {histo && (
        <div className="modal-fond" onClick={(e) => e.target === e.currentTarget && setHisto(null)}>
          <div className="card modal"><h2>Historique · {histo[0]?.reference}</h2>
            <Tableau lignes={histo} colonnes={[{ titre: "Version", rendu: (d) => `v${d.version}` }, { titre: "Statut", rendu: (d) => <Badge v={d.statut} /> },
              { titre: "Publiée", rendu: (d) => jour(d.date_publication) }, { titre: "Approbateur", cle: "approbateur" }, { titre: "Motif", cle: "motif_revision" }]} />
            <button className="btn ghost mt" onClick={() => setHisto(null)}>Fermer</button></div>
        </div>
      )}
      {form === "doc" && <Formulaire titre="Nouvelle procédure (version 1, brouillon)" onClose={() => setForm(null)}
        onSubmit={(v) => api("/procedures", { method: "POST", body: v }).then(() => { procs.reload(); carto.reload(); })} champs={[
          { nom: "reference", label: "Référence", requis: true, pattern: "[A-Z0-9-]{3,30}", aide: "Majuscules, chiffres et tirets, ex. PR-R02-03" },
          { nom: "titre", label: "Titre", requis: true, min: 5, max: 200 },
          { nom: "type_document", label: "Type", type: "select", requis: true, defaut: "PROCEDURE", options: ["PROCEDURE", "INSTRUCTION", "FORMULAIRE", "POLITIQUE", "MANUEL"] },
          { nom: "processus_id", label: "Processus", type: "select", requis: true, transform: Number, defaut: sel || "", options: carto.data.map((x) => ({ value: x.id, label: `${x.code} · ${x.nom}` })) },
          { nom: "redacteur", label: "Rédacteur", requis: true, min: 2 },
          { nom: "resume", label: "Objet et domaine d'application", type: "textarea", max: 4000 },
        ]} />}
      {form && form !== "doc" && <Formulaire titre={`Nouvelle version de ${form.reference}`} onClose={() => setForm(null)} libelle="Créer la version de travail"
        onSubmit={(v) => api(`/procedures/${form.id}/nouvelle-version`, { method: "POST", body: v }).then(() => procs.reload())} champs={[
          { nom: "motif_revision", label: "Motif de la révision", type: "textarea", requis: true, min: 5, aide: "Tracé dans l'historique des versions" },
          { nom: "resume", label: "Résumé mis à jour", type: "textarea", defaut: form.resume },
        ]} />}
    </Page>
  );
}
