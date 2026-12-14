import { useState } from "react";
import { api, peut } from "../api.js";
import { Badge, Etat, Formulaire, Page, Tableau, useApi } from "../ui.jsx";

const ONGLETS = [["utilisateurs", "Utilisateurs"], ["profils", "Profils et droits"], ["journal", "Journal d'audit"], ["notifications", "Notifications"], ["echanges", "Échanges et archivage"]];

function Droits({ data, reload }) {
  const [sel, setSel] = useState(data.profils[0]?.id);
  const p = data.profils.find((x) => x.id === sel);
  const [perms, setPerms] = useState(p?.permissions || {});
  const [msg, setMsg] = useState(null);
  const modifiable = peut("administration", "MODIFIER");
  const basculer = (m, a) => setPerms((old) => {
    const l = new Set(old[m] || []);
    l.has(a) ? l.delete(a) : l.add(a);
    return { ...old, [m]: [...l] };
  });
  return (
    <div className="card">
      <div className="tabs">{data.profils.map((x) => <button key={x.id} className={sel === x.id ? "on" : ""}
        onClick={() => { setSel(x.id); setPerms(x.permissions); setMsg(null); }}>{x.nom} ({x.utilisateurs})</button>)}</div>
      <p className="muted">{p?.description}</p>
      <div className="table-wrap"><table>
        <thead><tr><th>Module</th>{data.actions.map((a) => <th key={a} style={{ textAlign: "center" }}>{a.toLowerCase()}</th>)}</tr></thead>
        <tbody>{Object.entries(data.modules).map(([m, lib]) => (
          <tr key={m}><td>{lib}</td>{data.actions.map((a) => (
            <td key={a} style={{ textAlign: "center" }}><input type="checkbox" aria-label={`${lib} : ${a}`} disabled={!modifiable}
              checked={(perms[m] || []).includes(a)} onChange={() => basculer(m, a)} /></td>))}</tr>))}</tbody>
      </table></div>
      {modifiable && <div className="row mt"><button className="btn small" onClick={() => api(`/profils/${sel}/droits`, { method: "PUT", body: { permissions: perms } })
        .then(() => { setMsg("Droits enregistrés et tracés dans le journal."); reload(); }).catch((e) => setMsg(e.message))}>Enregistrer les droits</button>{msg && <span className="muted">{msg}</span>}</div>}
    </div>
  );
}

export default function Administration() {
  const [onglet, setOnglet] = useState("utilisateurs");
  const users = useApi("/utilisateurs");
  const profils = useApi("/profils");
  const [filtre, setFiltre] = useState("");
  const journal = useApi(onglet === "journal" ? `/journal?limit=200${filtre ? `&action=${filtre}` : ""}` : null, [onglet, filtre]);
  const notifs = useApi(onglet === "notifications" ? "/notifications?tout=true" : null, [onglet]);
  const [manifeste, setManifeste] = useState(null);
  const [form, setForm] = useState(false);
  const [msg, setMsg] = useState(null);
  if (!users.data || !profils.data) return <Etat {...(users.data ? profils : users)} />;
  return (
    <Page titre="Administration et fonctions transversales" lead="Comptes nominatifs, profils et droits par action, journal d'audit, notifications et échanges de données.">
      <div className="tabs">{ONGLETS.map(([k, l]) => <button key={k} className={onglet === k ? "on" : ""} onClick={() => setOnglet(k)}>{l}</button>)}</div>
      {msg && <p className="muted">{msg}</p>}
      {onglet === "utilisateurs" && <div className="card">
        {peut("administration", "CREER") && <button className="btn small" style={{ marginBottom: 12 }} onClick={() => setForm(true)}>Nouveau compte</button>}
        <Tableau lignes={users.data} colonnes={[
          { titre: "Utilisateur", rendu: (u) => <><strong>{u.nom}</strong><div className="muted">{u.email} · {u.fonction}</div></> },
          { titre: "Profil", cle: "profil" }, { titre: "Entité", cle: "entite" },
          { titre: "MFA", rendu: (u) => u.mfa_actif ? <Badge v="CONFORME" label="Activée" /> : <span className="muted">–</span> },
          { titre: "État", rendu: (u) => u.verrouille ? <Badge v="CRITIQUE" label="Verrouillé" /> : u.actif ? <Badge v="VERT" label="Actif" /> : <Badge v="ROUGE" label="Désactivé" /> },
          { titre: "", rendu: (u) => peut("administration", "MODIFIER") && <div className="row" style={{ gap: 6, flexWrap: "nowrap" }}>
            {u.verrouille && <button className="btn ghost small" onClick={() => api(`/utilisateurs/${u.id}`, { method: "PATCH", body: { deverrouiller: true } }).then(users.reload)}>Déverrouiller</button>}
            <button className="btn ghost small" onClick={() => api(`/utilisateurs/${u.id}`, { method: "PATCH", body: { actif: !u.actif } }).then(users.reload).catch((e) => setMsg(e.message))}>{u.actif ? "Désactiver" : "Réactiver"}</button></div> },
        ]} />
      </div>}
      {onglet === "profils" && <Droits data={profils.data} reload={profils.reload} />}
      {onglet === "journal" && <div className="card">
        <div className="row" style={{ marginBottom: 12 }}>
          <select value={filtre} onChange={(e) => setFiltre(e.target.value)} aria-label="Type d'opération">
            {["", "CONNEXION", "ECHEC_CONNEXION", "CONSULTATION", "CREATION", "MODIFICATION", "VALIDATION", "PUBLICATION", "SUPPRESSION", "EXPORT", "IMPORT"].map((a) => <option key={a} value={a}>{a || "Toutes opérations"}</option>)}
          </select>
          <span className="muted">Conservation minimale : 12 mois. Les accès API sont aussi journalisés dans un fichier quotidien (400 jours).</span>
        </div>
        {!journal.data ? <Etat {...journal} /> : <Tableau lignes={journal.data} colonnes={[
          { titre: "Horodatage", rendu: (e) => e.ts.slice(0, 19).replace("T", " ") }, { titre: "Utilisateur", cle: "acteur" },
          { titre: "Opération", cle: "action" }, { titre: "Objet", cle: "objet" }, { titre: "Adresse IP", cle: "ip" },
        ]} />}
      </div>}
      {onglet === "notifications" && <div className="card">{!notifs.data ? <Etat {...notifs} /> : <Tableau lignes={notifs.data} vide="Aucune notification." colonnes={[
        { titre: "Date", rendu: (n) => n.date_creation.slice(0, 16).replace("T", " ") }, { titre: "Destinataire", cle: "destinataire" },
        { titre: "Type", cle: "type" }, { titre: "Message", cle: "message" }, { titre: "Lue", rendu: (n) => (n.lue ? "oui" : "non") },
      ]} />}</div>}
      {onglet === "echanges" && <div className="card">
        <h2>Système d'archivage électronique</h2>
        <p style={{ fontSize: 14 }}>Le manifeste ci-dessous liste les documents publiés et archivés au format pivot attendu par le connecteur du SAE (PDF/A-2b, durée de conservation).</p>
        <button className="btn small" onClick={() => api("/archivage/manifeste").then(setManifeste)}>Générer le manifeste</button>
        {manifeste && <pre style={{ maxHeight: 320, overflow: "auto", fontSize: 12, background: "var(--page)", padding: 12, borderRadius: 8 }}>{JSON.stringify(manifeste, null, 2)}</pre>}
        {peut("administration", "SUPPRIMER") && <><h2 className="mt">Rétention du journal</h2>
          <button className="btn ghost small" onClick={() => api("/journal/purge", { method: "POST" }).then((r) => setMsg(`${r.purgees} entrée(s) de plus de 13 mois purgée(s).`))}>Purger les entrées de plus de 13 mois</button></>}
      </div>}
      {form && <Formulaire titre="Nouveau compte nominatif" onClose={() => setForm(false)} onSubmit={(v) => api("/utilisateurs", { method: "POST", body: v }).then(users.reload)} champs={[
        { nom: "email", label: "Adresse e-mail", type: "email", requis: true },
        { nom: "nom", label: "Nom complet", requis: true, min: 3 },
        { nom: "fonction", label: "Fonction" },
        { nom: "profil_id", label: "Profil", type: "select", requis: true, transform: Number, options: profils.data.profils.map((p) => ({ value: p.id, label: p.nom })) },
        { nom: "mot_de_passe", label: "Mot de passe initial", type: "password", requis: true, min: 12, aide: "12 caractères, une majuscule, un chiffre, un caractère spécial" },
      ]} />}
    </Page>
  );
}
