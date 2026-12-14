import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { getSession, peut, setSession } from "./api.js";
import { T, changerLangue, langue } from "./i18n.js";
import Login from "./pages/Login.jsx";
import TableauDeBord from "./pages/TableauDeBord.jsx";
import Processus from "./pages/Processus.jsx";
import Risques from "./pages/Risques.jsx";
import Controles from "./pages/Controles.jsx";
import Audits from "./pages/Audits.jsx";
import Gouvernance from "./pages/Gouvernance.jsx";
import Conformite from "./pages/Conformite.jsx";
import Evenements from "./pages/Evenements.jsx";
import Actions from "./pages/Actions.jsx";
import Qualite from "./pages/Qualite.jsx";
import Indicateurs from "./pages/Indicateurs.jsx";
import IA from "./pages/IA.jsx";
import Administration from "./pages/Administration.jsx";
import Portail from "./pages/Portail.jsx";

const NAV = [
  ["Pilotage", [["/", "tableau", "indicateurs"], ["/indicateurs", "indicateurs", "indicateurs"]]],
  ["GRC", [["/processus", "processus", "processus"], ["/risques", "risques", "risques"], ["/controles", "controles", "controles"],
    ["/audits", "audits", "audits"], ["/gouvernance", "gouvernance", "gouvernance"], ["/conformite", "conformite", "conformite"]]],
  ["Suivi", [["/evenements", "evenements", "evenements"], ["/actions", "actions", "actions"]]],
  ["SMQ", [["/qualite", "qualite", "qualite"]]],
  ["Plateforme", [["/ia", "ia", null], ["/administration", "administration", "administration"]]],
];

function Layout({ children }) {
  const s = getSession();
  const nav = useNavigate();
  const [l, setL] = useState(langue());
  useEffect(() => changerLangue(l), [l]);
  if (!s) return <Navigate to="/login" replace />;
  const t = T[l];
  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">SIGU · CRI Souss-Massa</div>
        <div className="brand-sub">{t.soustitre}</div>
        <button className="lang" onClick={() => setL(l === "fr" ? "ar" : "fr")} lang={l === "fr" ? "ar" : "fr"}>{t.langue}</button>
        <nav className="nav">
          {NAV.map(([groupe, liens]) => {
            const visibles = liens.filter(([, , m]) => !m || peut(m));
            if (!visibles.length) return null;
            return <div key={groupe}><div className="groupe">{groupe}</div>
              {visibles.map(([to, cle]) => <NavLink key={to} to={to} end={to === "/"}>{t[cle]}</NavLink>)}</div>;
          })}
          <div className="groupe">Public</div>
          <NavLink to="/portail">{t.portail} ↗</NavLink>
        </nav>
        <div className="user">
          {s.utilisateur.nom}<br /><span style={{ opacity: .7 }}>{s.utilisateur.profil}</span><br />
          <button onClick={() => { setSession(null); nav("/login"); }}>{t.deconnexion}</button>
        </div>
      </aside>
      <main>{children}</main>
    </div>
  );
}

export default function App() {
  const p = (el) => <Layout>{el}</Layout>;
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/portail" element={<Portail />} />
      <Route path="/" element={p(<TableauDeBord />)} />
      <Route path="/indicateurs" element={p(<Indicateurs />)} />
      <Route path="/indicateurs/:id" element={p(<Indicateurs />)} />
      <Route path="/processus" element={p(<Processus />)} />
      <Route path="/risques" element={p(<Risques />)} />
      <Route path="/controles" element={p(<Controles />)} />
      <Route path="/audits" element={p(<Audits />)} />
      <Route path="/gouvernance" element={p(<Gouvernance />)} />
      <Route path="/conformite" element={p(<Conformite />)} />
      <Route path="/evenements" element={p(<Evenements />)} />
      <Route path="/actions" element={p(<Actions />)} />
      <Route path="/qualite" element={p(<Qualite />)} />
      <Route path="/ia" element={p(<IA />)} />
      <Route path="/administration" element={p(<Administration />)} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
