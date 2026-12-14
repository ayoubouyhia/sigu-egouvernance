import { useState } from "react";
import { api, jour, peut } from "../api.js";
import { Badge, Etat, Export, Formulaire, Page, Stat, Tableau, useApi } from "../ui.jsx";

export default function Controles() {
  const { data, loading, error, reload } = useApi("/controles");
  const procs = useApi("/processus");
  const risques = useApi(peut("risques") ? "/risques" : null);
  const [form, setForm] = useState(null);
  if (!data) return <Etat loading={loading} error={error} />;
  const testes = data.filter((c) => c.dernier_resultat);
  const n = (r) => testes.filter((c) => c.dernier_resultat === r).length;
  return (
    <Page titre="Contrôle interne" lead="Bibliothèque des contrôles, planification des tests selon leur fréquence et évaluation de leur efficacité."
      outils={<><Export objet="controles" />{peut("controles", "CREER") && <button className="btn small" onClick={() => setForm("nouveau")}>Nouveau contrôle</button>}</>}>
      <div className="grid g4">
        <Stat label="Contrôles" value={data.length} note={`${data.filter((c) => c.nature === "PREVENTIF").length} préventifs, ${data.filter((c) => c.nature === "DETECTIF").length} détectifs`} />
        <Stat label="Efficaces au dernier test" value={n("EFFICACE")} note={`sur ${testes.length} testés`} />
        <Stat label="Partiellement efficaces ou inefficaces" value={n("PARTIELLEMENT_EFFICACE") + n("INEFFICACE")} alerte={n("INEFFICACE") > 0} />
        <Stat label="Tests en retard" value={data.filter((c) => c.en_retard).length} alerte={data.some((c) => c.en_retard)} note="Date de prochain test dépassée" />
      </div>
      <div className="card mt">
        <Tableau lignes={data} colonnes={[
          { titre: "Contrôle", rendu: (c) => <><strong>{c.libelle}</strong><div className="muted">{c.code} · {c.processus_code} · {c.nature.toLowerCase()} · {c.mode.toLowerCase()}</div></> },
          { titre: "Risque couvert", cle: "risque_code" },
          { titre: "Fréquence", rendu: (c) => `${c.frequence_jours} j` },
          { titre: "Dernier test", rendu: (c) => <>{jour(c.dernier_test)}<div><Badge v={c.dernier_resultat} /></div></> },
          { titre: "Prochain test", rendu: (c) => c.en_retard ? <Badge v="EN_RETARD" label={jour(c.prochain_test)} /> : jour(c.prochain_test) },
          { titre: "Responsable", cle: "responsable" },
          { titre: "", rendu: (c) => peut("controles", "CREER") && <button className="btn small" onClick={() => setForm(c)}>Enregistrer un test</button> },
        ]} />
      </div>
      {form === "nouveau" && <Formulaire titre="Nouveau contrôle" onClose={() => setForm(null)} onSubmit={(v) => api("/controles", { method: "POST", body: v }).then(reload)} champs={[
        { nom: "code", label: "Code", requis: true, pattern: "[A-Z0-9-]{2,16}", aide: "Ex. CTL-18" },
        { nom: "libelle", label: "Libellé", requis: true, min: 5 },
        { nom: "processus_id", label: "Processus", type: "select", requis: true, transform: Number, options: (procs.data || []).map((p) => ({ value: p.id, label: `${p.code} · ${p.nom}` })) },
        { nom: "risque_id", label: "Risque couvert", type: "select", transform: Number, options: (risques.data || []).map((r) => ({ value: r.id, label: `${r.code} · ${r.libelle}` })) },
        { nom: "nature", label: "Nature", type: "select", requis: true, defaut: "PREVENTIF", options: [{ value: "PREVENTIF", label: "Préventif" }, { value: "DETECTIF", label: "Détectif" }] },
        { nom: "frequence_jours", label: "Fréquence de test (jours)", type: "number", min: 1, max: 365, requis: true, defaut: 90 },
        { nom: "responsable", label: "Responsable", requis: true },
      ]} />}
      {form && form !== "nouveau" && <Formulaire titre={`Test · ${form.code}`} onClose={() => setForm(null)}
        onSubmit={(v) => api(`/controles/${form.id}/tests`, { method: "POST", body: v }).then(reload)} champs={[
          { nom: "date_test", label: "Date du test", type: "date", requis: true, defaut: new Date().toISOString().slice(0, 10), max: new Date().toISOString().slice(0, 10) },
          { nom: "resultat", label: "Résultat", type: "select", requis: true, options: ["EFFICACE", "PARTIELLEMENT_EFFICACE", "INEFFICACE"], aide: "Met à jour la maîtrise du risque couvert" },
          { nom: "commentaire", label: "Constats et preuves", type: "textarea" },
        ]} />}
    </Page>
  );
}
