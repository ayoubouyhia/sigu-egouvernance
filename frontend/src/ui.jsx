import { useEffect, useState } from "react";
import { api, telecharger } from "./api.js";

const ICONES = { VERT: "✓", CONFORME: "✓", EFFICACE: "✓", CLOTUREE: "✓", CLOTURE: "✓", PUBLIEE: "✓", STABLE: "✓", FAIBLE: "✓", PV_VALIDE: "✓", CONFIRMEE: "✓",
  ORANGE: "!", PARTIEL: "!", PARTIELLEMENT_EFFICACE: "!", MODERE: "!", A_SURVEILLER: "!", A_VALIDER: "?", A_QUALIFIER: "?", EN_VALIDATION: "?", MAJEURE: "!", MOYENNE: "!",
  ROUGE: "✕", NON_CONFORME: "✕", INEFFICACE: "✕", ELEVE: "✕", CRITIQUE: "▲", DERIVE: "✕", HAUTE: "▲", NC_MAJEURE: "✕", NC_MINEURE: "!", EN_RETARD: "✕" };
export const LIBELLES = { VERT: "Cible atteinte", ORANGE: "À surveiller", ROUGE: "Hors cible", CONFORME: "Conforme", PARTIEL: "Partiel",
  NON_CONFORME: "Non conforme", NON_EVALUE: "Non évalué", EFFICACE: "Efficace", PARTIELLEMENT_EFFICACE: "Partiellement efficace",
  INEFFICACE: "Inefficace", NON_EFFICACE: "Non efficace", A_LANCER: "À lancer", EN_COURS: "En cours", A_VALIDER: "À valider", CLOTUREE: "Clôturée",
  ANNULEE: "Annulée", DECLARE: "Déclaré", A_QUALIFIER: "À qualifier", EN_TRAITEMENT: "En traitement", CLOTURE: "Clôturé",
  BROUILLON: "Brouillon", EN_VALIDATION: "En validation", PUBLIEE: "Publiée", ARCHIVEE: "Archivée", FAIBLE: "Faible", MODERE: "Modéré",
  ELEVE: "Élevé", CRITIQUE: "Critique", MINEURE: "Mineure", MAJEURE: "Majeure", BASSE: "Basse", MOYENNE: "Moyenne", HAUTE: "Haute",
  PLANIFIE: "Planifié", RAPPORT: "Rapport", PLANIFIEE: "Planifiée", TENUE: "Tenue", PV_VALIDE: "PV validé", NC_MAJEURE: "NC majeure",
  NC_MINEURE: "NC mineure", OBSERVATION: "Observation", POINT_FORT: "Point fort", STABLE: "Stable", A_SURVEILLER: "À surveiller",
  DERIVE: "Dérive", NOUVELLE: "Nouvelle", CONFIRMEE: "Confirmée", FAUX_POSITIF: "Faux positif", INCIDENT: "Incident",
  RECLAMATION: "Réclamation", NON_CONFORMITE: "Non-conformité", MANAGEMENT: "Management", REALISATION: "Réalisation", SUPPORT: "Support",
  CORRECTIVE: "Corrective", PREVENTIVE: "Préventive", AMELIORATION: "Amélioration", TRAITEMENT_RISQUE: "Traitement de risque",
  RECOMMANDATION: "Recommandation", CONSTAT: "Constat d'audit", RISQUE: "Risque", DECISION: "Décision d'instance", EVENEMENT: "Événement",
  EXIGENCE: "Écart de conformité", REVUE: "Revue / direction", INTERNE: "Interne", EXTERNE: "Externe", QUALITE: "Qualité",
  INVESTISSEUR: "Investisseur", AUDIT: "Audit", EN_RETARD: "En retard" };
const TON = { ok: ["VERT", "CONFORME", "EFFICACE", "CLOTUREE", "CLOTURE", "PUBLIEE", "STABLE", "FAIBLE", "PV_VALIDE", "CONFIRMEE", "POINT_FORT"],
  warn: ["ORANGE", "PARTIEL", "PARTIELLEMENT_EFFICACE", "MODERE", "A_SURVEILLER", "A_VALIDER", "A_QUALIFIER", "EN_VALIDATION", "MAJEURE", "MOYENNE", "NC_MINEURE", "OBSERVATION"],
  bad: ["ROUGE", "NON_CONFORME", "INEFFICACE", "NON_EFFICACE", "ELEVE", "CRITIQUE", "DERIVE", "HAUTE", "NC_MAJEURE", "EN_RETARD"] };
const ton = (v) => (TON.ok.includes(v) ? "ok" : TON.warn.includes(v) ? "warn" : TON.bad.includes(v) ? "bad" : "neutre");

// Le statut n'est jamais porté par la seule couleur : icône + libellé.
export function Badge({ v, label }) {
  if (!v) return <span className="muted">–</span>;
  return <span className={`badge t-${ton(v)}`}>{ICONES[v] && <span aria-hidden>{ICONES[v]}</span>}{label || LIBELLES[v] || v}</span>;
}

export function Stat({ label, value, note, alerte }) {
  return (
    <div className={`card stat ${alerte ? "alerte" : ""}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  );
}

export function useApi(path, deps = []) {
  const [state, set] = useState({ data: null, error: null, loading: true });
  const reload = () => (!path ? Promise.resolve() : api(path).then((data) => set({ data, error: null, loading: false }))
    .catch((e) => set({ data: null, error: e.message, loading: false })));
  useEffect(() => { reload(); }, deps); // eslint-disable-line
  return { ...state, reload };
}

export function Etat({ loading, error }) {
  if (loading) return <p className="muted">Chargement…</p>;
  if (error) return <p className="error">{error}</p>;
  return null;
}

export function Page({ titre, lead, children, outils }) {
  return (
    <>
      <div className="entete">
        <div><h1>{titre}</h1>{lead && <p className="lead">{lead}</p>}</div>
        {outils && <div className="row">{outils}</div>}
      </div>
      {children}
    </>
  );
}

export function Export({ objet }) {
  const [err, setErr] = useState(null);
  return <>
    <button className="btn ghost small" onClick={() => telecharger(`/export/${objet}.csv`, `sigu_${objet}.csv`).catch((e) => setErr(e.message))}>Exporter (CSV)</button>
    {err && <span className="error">{err}</span>}
  </>;
}

/** Formulaire générique : contrôle de saisie, calendrier pour les dates, info-bulles d'aide (CPS exigence 09). */
export function Formulaire({ titre, champs, initial = {}, onSubmit, onClose, libelle = "Enregistrer" }) {
  const [v, setV] = useState(() => Object.fromEntries(champs.map((c) => [c.nom, initial[c.nom] ?? c.defaut ?? ""])));
  const [err, setErr] = useState(null);
  const [envoi, setEnvoi] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setErr(null);
    const out = {};
    for (const c of champs) {
      let x = v[c.nom];
      if (x === "" || x == null) { if (c.requis) return setErr(`Champ obligatoire : ${c.label}`); continue; }
      if (c.type === "number") x = Number(x);
      if (c.transform) x = c.transform(x);
      out[c.nom] = x;
    }
    setEnvoi(true);
    try { await onSubmit(out); onClose?.(); } catch (e2) { setErr(e2.message); } finally { setEnvoi(false); }
  }
  return (
    <div className="modal-fond" role="dialog" aria-modal="true" aria-label={titre} onClick={(e) => e.target === e.currentTarget && onClose?.()}>
      <form className="card modal" onSubmit={submit}>
        <h2>{titre}</h2>
        {champs.map((c) => (
          <label key={c.nom} title={c.aide}>
            <span>{c.label}{c.requis && " *"}{c.aide && <span className="aide" aria-label={c.aide}> ⓘ</span>}</span>
            {c.type === "select" ? (
              <select value={v[c.nom]} required={c.requis} onChange={(e) => setV({ ...v, [c.nom]: e.target.value })}>
                <option value="">— Choisir —</option>
                {c.options.map((o) => <option key={o.value ?? o} value={o.value ?? o}>{o.label ?? LIBELLES[o] ?? o}</option>)}
              </select>
            ) : c.type === "textarea" ? (
              <textarea value={v[c.nom]} required={c.requis} minLength={c.min} maxLength={c.max} spellCheck lang={c.lang || "fr"}
                onChange={(e) => setV({ ...v, [c.nom]: e.target.value })} />
            ) : (
              <input type={c.type || "text"} value={v[c.nom]} required={c.requis} min={c.min} max={c.max} step={c.step}
                minLength={c.type ? undefined : c.min} maxLength={c.type ? undefined : c.max} pattern={c.pattern} spellCheck={!c.type}
                onChange={(e) => setV({ ...v, [c.nom]: e.target.value })} />
            )}
          </label>
        ))}
        {err && <p className="error">{err}</p>}
        <div className="row mt"><button className="btn" disabled={envoi}>{envoi ? "Envoi…" : libelle}</button>
          <button type="button" className="btn ghost" onClick={onClose}>Annuler</button></div>
      </form>
    </div>
  );
}

export function Tableau({ colonnes, lignes, onClic, vide = "Aucun élément." }) {
  if (!lignes?.length) return <p className="muted">{vide}</p>;
  return (
    <div className="table-wrap"><table>
      <thead><tr>{colonnes.map((c) => <th key={c.titre} className={c.num ? "num" : ""}>{c.titre}</th>)}</tr></thead>
      <tbody>{lignes.map((l, i) => (
        <tr key={l.id ?? i} className={onClic ? "clic" : ""} onClick={() => onClic?.(l)}>
          {colonnes.map((c) => <td key={c.titre} className={c.num ? "num" : ""}>{c.rendu ? c.rendu(l) : l[c.cle]}</td>)}
        </tr>))}</tbody>
    </table></div>
  );
}

export function Tip({ active, payload, label, fmtLabel, rows }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="tooltip"><b>{fmtLabel ? fmtLabel(label) : label}</b>
      {(rows ? rows(payload) : payload.map((p) => [p.name, p.value, p.color])).map(([n, v, c], i) => (
        <div key={i} className="row" style={{ gap: 6 }}>{c && <span style={{ width: 8, height: 8, borderRadius: 2, background: c }} />}<span>{n} : <strong>{v}</strong></span></div>
      ))}
    </div>
  );
}

export const mois = (iso) => new Date(iso).toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });
export const dans = (j) => new Date(Date.now() + j * 864e5).toISOString().slice(0, 10);
