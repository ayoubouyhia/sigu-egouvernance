import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, setSession } from "../api.js";

const COMPTES = [["directrice@crism.ma", "Direction"], ["qualite@crism.ma", "Responsable qualité et risques"],
  ["auditeur@crism.ma", "Auditeur interne"], ["pilote.crui@crism.ma", "Pilote de processus"], ["agent@crism.ma", "Contributeur"],
  ["admin@crism.ma", "Administrateur (MFA)"]];

export default function Login() {
  const [email, setEmail] = useState(COMPTES[0][0]);
  const [password, setPassword] = useState("");
  const [mfa, setMfa] = useState(null);
  const [code, setCode] = useState("");
  const [err, setErr] = useState(null);
  const nav = useNavigate();

  async function connecter(e) {
    e.preventDefault();
    setErr(null);
    try {
      const r = await api("/auth/login", { method: "POST", body: { email, password } });
      if (r.mfa_requis) return setMfa(r);
      setSession(r);
      nav("/");
    } catch (e2) { setErr(e2.message); }
  }
  async function verifier(e) {
    e.preventDefault();
    setErr(null);
    try { setSession(await api("/auth/mfa", { method: "POST", body: { challenge: mfa.challenge, code } })); nav("/"); }
    catch (e2) { setErr(e2.message); }
  }

  return (
    <div className="login">
      {!mfa ? (
        <form className="card" onSubmit={connecter}>
          <h1>SIGU · CRI Souss-Massa</h1>
          <p className="lead">Plateforme intégrée de gouvernance, risques, conformité et qualité</p>
          <label htmlFor="email">Compte (démonstration)</label>
          <select id="email" value={email} onChange={(e) => setEmail(e.target.value)} style={{ width: "100%" }}>
            {COMPTES.map(([m, p]) => <option key={m} value={m}>{m} · {p}</option>)}
          </select>
          <label htmlFor="pw">Mot de passe</label>
          <input id="pw" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} style={{ width: "100%" }} />
          <p className="muted">Mot de passe de démonstration : voir le README. 5 échecs verrouillent le compte 15 minutes.</p>
          {err && <p className="error">{err}</p>}
          <button className="btn" style={{ width: "100%", marginTop: 8 }}>Se connecter</button>
          <p className="muted" style={{ marginTop: 16 }}>Investisseur ? <Link to="/portail">Déposer une réclamation</Link></p>
        </form>
      ) : (
        <form className="card" onSubmit={verifier}>
          <h1>Vérification en deux étapes</h1>
          <p className="lead">Les comptes d'administration exigent un second facteur.</p>
          {mfa.enrolement && (
            <div className="card" style={{ padding: 12, marginBottom: 12 }}>
              <p style={{ margin: 0, fontSize: 13 }}>Premier accès : ajoutez cette clé dans votre application d'authentification (Google Authenticator, Microsoft Authenticator…).</p>
              <code style={{ display: "block", margin: "8px 0", wordBreak: "break-all" }}>{mfa.enrolement.secret}</code>
              <p className="muted" style={{ margin: 0 }}>En démonstration : <code>python -m app.totp admin@crism.ma</code> affiche le code courant.</p>
            </div>
          )}
          <label htmlFor="code">Code à 6 chiffres</label>
          <input id="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} style={{ width: "100%", letterSpacing: 4, fontSize: 18 }} />
          {err && <p className="error">{err}</p>}
          <button className="btn" style={{ width: "100%", marginTop: 8 }}>Vérifier</button>
        </form>
      )}
    </div>
  );
}
