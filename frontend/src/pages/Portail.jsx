import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Badge } from "../ui.jsx";

export default function Portail() {
  const [texte, setTexte] = useState("");
  const [res, setRes] = useState(null);
  const [num, setNum] = useState("");
  const [suivi, setSuivi] = useState(null);
  const [err, setErr] = useState(null);
  async function deposer(e) {
    e.preventDefault(); setErr(null);
    try { setRes(await api("/public/reclamations", { method: "POST", body: { texte } })); setTexte(""); } catch (e2) { setErr(e2.message); }
  }
  async function suivre(e) {
    e.preventDefault(); setErr(null);
    try { setSuivi(await api(`/public/reclamations/${encodeURIComponent(num.trim())}`)); } catch (e2) { setErr(e2.message); setSuivi(null); }
  }
  return (
    <div className="citoyen">
      <h1>Centre Régional d'Investissement Souss-Massa · Réclamations</h1>
      <p className="lead">Signalez une difficulté liée à votre dossier, en français, en arabe ou en darija. Aucune donnée personnelle n'est demandée.</p>
      <form className="card" onSubmit={deposer}>
        <label htmlFor="t">Votre réclamation</label>
        <textarea id="t" value={texte} onChange={(e) => setTexte(e.target.value)} required minLength={15} maxLength={3000} spellCheck
          placeholder="Ex. : Mon dossier d'investissement est en attente de la décision de la commission depuis trois mois" />
        <div className="mt"><button className="btn">Envoyer</button></div>
      </form>
      {err && <p className="error">{err}</p>}
      {res && (
        <div className="card mt result">
          <h2>Réclamation enregistrée · n° {res.numero_suivi}</h2>
          <p style={{ fontSize: 14 }}>Orientée vers : <strong>{res.service}</strong></p>
          <p className="row" style={{ gap: 8 }}>Gravité <Badge v={res.gravite} /> Statut <Badge v={res.statut} /></p>
          <p className="muted">Conservez ce numéro pour suivre votre demande.</p>
        </div>
      )}
      <form className="card mt row" onSubmit={suivre}>
        <input value={num} onChange={(e) => setNum(e.target.value)} placeholder="EVT-2026-00123" aria-label="Numéro de suivi" />
        <button className="btn ghost">Suivre ma demande</button>
        {suivi && <span className="row" style={{ gap: 8 }}><Badge v={suivi.statut} /> {suivi.service}</span>}
      </form>
      <p className="muted mt"><Link to="/login">Espace des agents du CRI</Link></p>
    </div>
  );
}
