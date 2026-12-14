import { useState } from "react";
import { api, fmt, getSession, jour, pct, peut } from "../api.js";
import { Badge, Etat, Export, Formulaire, LIBELLES, Page, Tableau, dans, useApi } from "../ui.jsx";

const ORIGINES = ["", "CONSTAT", "RISQUE", "DECISION", "EVENEMENT", "EXIGENCE", "REVUE"];

function Facteurs({ a }) {
  if (!a.facteurs?.length) return <p className="muted">Aucun facteur ne se distingue d'une action type.</p>;
  const max = Math.max(0.05, ...a.facteurs.map((f) => Math.abs(f.impact)));
  return a.facteurs.map((f) => (
    <div key={f.variable} className="facteur">
      <span>{f.facteur} <span className="muted">({String(f.valeur)})</span></span>
      <div className="bar"><span style={{ width: `${Math.abs(f.impact) / max * 100}%`, background: f.impact > 0 ? "var(--critical)" : "var(--good)" }} /></div>
      <strong style={{ textAlign: "right", color: f.impact > 0 ? "var(--critical)" : "var(--good-ink)" }}>{f.impact > 0 ? "+" : ""}{fmt(f.impact * 100, 0)} pts</strong>
    </div>
  ));
}

export default function Actions() {
  const [statut, setStatut] = useState("OUVERTES");
  const [origine, setOrigine] = useState("");
  const liste = useApi(`/actions?statut=${statut}${origine ? `&origine=${origine}` : ""}`, [statut, origine]);
  const procs = useApi("/processus");
  const [sel, setSel] = useState(null);
  const [form, setForm] = useState(null);
  const [msg, setMsg] = useState(null);
  const a = liste.data?.find((x) => x.id === sel);
  const moi = getSession()?.utilisateur?.nom;
  const relancer = () => api("/relances", { method: "POST" }).then((r) => setMsg(`${r.nouvelles_notifications} relance(s) envoyée(s).`)).catch((e) => setMsg(e.message));
  return (
    <Page titre="Recommandations et plans d'action" lead="Référentiel unique des actions, quelle que soit leur origine. Le modèle d'IA estime le risque de retard de chaque action ouverte."
      outils={<><Export objet="actions" />{peut("actions", "VALIDER") && <button className="btn ghost small" onClick={relancer}>Envoyer les relances</button>}
        {peut("actions", "CREER") && <button className="btn small" onClick={() => setForm("nouveau")}>Nouvelle action</button>}</>}>
      {msg && <p className="muted">{msg}</p>}
      <div className="row" style={{ marginBottom: 12 }}>
        <div className="tabs" style={{ margin: 0 }}>{[["OUVERTES", "Ouvertes"], ["A_VALIDER", "À valider"], ["CLOTUREE", "Clôturées"], ["", "Toutes"]].map(([v, l]) =>
          <button key={v} className={statut === v ? "on" : ""} onClick={() => setStatut(v)}>{l}</button>)}</div>
        <select value={origine} onChange={(e) => setOrigine(e.target.value)} aria-label="Origine">{ORIGINES.map((o) => <option key={o} value={o}>{o ? LIBELLES[o] : "Toutes origines"}</option>)}</select>
      </div>
      <div className="grid" style={{ gridTemplateColumns: a ? "minmax(0,1.3fr) minmax(0,1fr)" : "1fr" }}>
        <div className="card">{!liste.data ? <Etat {...liste} /> : <Tableau lignes={liste.data} onClic={(x) => setSel(x.id)} colonnes={[
          { titre: "Action", rendu: (x) => <><strong>{x.libelle}</strong><div className="muted">{x.code} · {LIBELLES[x.type]} · {LIBELLES[x.origine_type]} · {x.processus_code}</div></> },
          { titre: "Responsable", cle: "responsable" },
          { titre: "Échéance", rendu: (x) => x.en_retard ? <Badge v="EN_RETARD" label={`${jour(x.echeance)} (+${x.jours_retard} j)`} /> : jour(x.echeance) },
          { titre: "Avancement", rendu: (x) => <><div className="bar"><span style={{ width: `${x.avancement * 100}%` }} /></div><span className="muted">{pct(x.avancement)}</span></> },
          { titre: "Statut", rendu: (x) => <Badge v={x.statut} /> },
          { titre: "Risque de retard (IA)", rendu: (x) => x.risque_retard == null ? "–" : <Badge v={x.niveau_risque_retard} label={pct(x.risque_retard)} /> },
        ]} />}</div>
        {a && (
          <div className="card sticky">
            <h2>{a.code}</h2>
            <p style={{ fontSize: 14 }}>{a.libelle}</p>
            <p className="muted">{LIBELLES[a.type]} · origine : {LIBELLES[a.origine_type]} · priorité {LIBELLES[a.priorite].toLowerCase()} · {a.nb_relances} relance(s)</p>
            {a.justificatif && <p style={{ fontSize: 13 }}><strong>Justificatif :</strong> {a.justificatif}</p>}
            {a.valide_par && <p className="muted">Clôture validée par {a.valide_par} le {jour(a.date_cloture)}{a.efficacite && <> · <Badge v={a.efficacite} /></>}</p>}
            {a.risque_retard != null && <><h2 className="mt">Pourquoi ce risque de retard ({pct(a.risque_retard)}) ?</h2><Facteurs a={a} />
              <p className="muted">Effet de chaque facteur sur la probabilité, comparé à une action médiane.</p></>}
            <div className="row mt">
              {peut("actions", "MODIFIER") && ["A_LANCER", "EN_COURS"].includes(a.statut) && <button className="btn small" onClick={() => setForm({ maj: a })}>Mettre à jour</button>}
              {peut("actions", "VALIDER") && a.statut === "A_VALIDER" && (a.responsable === moi
                ? <span className="muted">Vous êtes responsable de cette action : un autre valideur doit la clôturer.</span>
                : <button className="btn small" onClick={() => setForm({ cloture: a })}>Valider la clôture</button>)}
            </div>
          </div>
        )}
      </div>
      {form === "nouveau" && <Formulaire titre="Nouvelle action" onClose={() => setForm(null)} onSubmit={(v) => api("/actions", { method: "POST", body: v }).then(liste.reload)} champs={[
        { nom: "libelle", label: "Action", type: "textarea", requis: true, min: 5 },
        { nom: "type", label: "Type", type: "select", requis: true, defaut: "AMELIORATION", options: ["CORRECTIVE", "PREVENTIVE", "AMELIORATION", "TRAITEMENT_RISQUE", "RECOMMANDATION"] },
        { nom: "processus_id", label: "Processus", type: "select", requis: true, transform: Number, options: (procs.data || []).map((p) => ({ value: p.id, label: `${p.code} · ${p.nom}` })) },
        { nom: "responsable", label: "Responsable", requis: true },
        { nom: "echeance", label: "Échéance", type: "date", requis: true, defaut: dans(60), min: dans(0) },
        { nom: "priorite", label: "Priorité", type: "select", requis: true, defaut: "MOYENNE", options: ["BASSE", "MOYENNE", "HAUTE"] },
      ]} />}
      {form?.maj && <Formulaire titre={`Mettre à jour ${form.maj.code}`} onClose={() => setForm(null)} initial={{ avancement: Math.round(form.maj.avancement * 100), echeance: form.maj.echeance }}
        onSubmit={(v) => api(`/actions/${form.maj.id}`, { method: "PATCH", body: { ...v, avancement: v.avancement != null ? v.avancement / 100 : undefined } }).then(liste.reload)} champs={[
          { nom: "avancement", label: "Avancement (%)", type: "number", min: 0, max: 100, requis: true },
          { nom: "echeance", label: "Échéance", type: "date", requis: true },
          { nom: "justificatif", label: "Justificatif / preuve de réalisation", type: "textarea", aide: "Obligatoire pour demander la clôture" },
          { nom: "statut", label: "Demander la clôture ?", type: "select", options: [{ value: "A_VALIDER", label: "Oui, soumettre à validation" }] },
        ]} />}
      {form?.cloture && <Formulaire titre={`Clôture de ${form.cloture.code}`} onClose={() => setForm(null)} libelle="Enregistrer la décision"
        onSubmit={(v) => api(`/actions/${form.cloture.id}/cloture`, { method: "POST", body: v }).then(liste.reload)} champs={[
          { nom: "decision", label: "Décision", type: "select", requis: true, options: [{ value: "VALIDER", label: "Valider la clôture" }, { value: "REFUSER", label: "Refuser (retour en cours)" }] },
          { nom: "efficacite", label: "Efficacité constatée", type: "select", options: [{ value: "EFFICACE", label: "Efficace" }, { value: "NON_EFFICACE", label: "Non efficace" }], aide: "Obligatoire pour une action corrective (ISO 9001 § 10.2)" },
          { nom: "commentaire", label: "Commentaire", type: "textarea" },
        ]} />}
    </Page>
  );
}
