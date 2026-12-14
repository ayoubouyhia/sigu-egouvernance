import { useNavigate, useParams } from "react-router-dom";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from "recharts";
import { fmt } from "../api.js";
import { Badge, Etat, Tip, mois, useApi } from "../ui.jsx";

export default function Indicateurs() {
  const { id } = useParams();
  const nav = useNavigate();
  const liste = useApi("/indicateurs");
  const kid = id || liste.data?.[0]?.id;
  const det = useApi(kid ? `/indicateurs/${kid}` : null, [kid]);

  if (!liste.data) return <Etat {...liste} />;
  const k = det.data;
  let serie = [];
  if (k) {
    const anomalies = new Set(k.anomalies.map((a) => a.periode));
    serie = k.historique.map((h) => ({ periode: h.periode, reel: h.valeur, anomalie: anomalies.has(h.periode) ? h.valeur : null }));
    const der = serie[serie.length - 1];
    der.prevision = der.reel; der.bande = [der.reel, der.reel];
    k.prevision.points.forEach((p) => serie.push({ periode: p.periode, prevision: p.prevision, bande: [p.bas80, p.haut80] }));
  }

  return (
    <>
      <h1>Indicateurs et prévisions</h1>
      <p className="lead">Indicateurs GRC et objectifs qualité : historique sur 36 mois, prévision à 6 mois (Holt-Winters) et anomalies détectées par l'IA.</p>
      <div className="row" style={{ marginBottom: 16 }}>
        <select value={kid || ""} onChange={(e) => nav(`/indicateurs/${e.target.value}`)} aria-label="Choisir un indicateur">
          {liste.data.map((x) => <option key={x.id} value={x.id}>{x.volet} · {x.processus_code} · {x.nom}</option>)}
        </select>
      </div>
      {!k ? <Etat {...det} /> : (
        <>
          <div className="grid g4">
            <div className="card"><div className="stat-label">Dernière valeur ({mois(k.periode)})</div>
              <div className="stat-value">{fmt(k.valeur)} <small style={{ fontSize: 14 }}>{k.unite}</small></div><Badge v={k.statut} /></div>
            <div className="card"><div className="stat-label">Cible</div>
              <div className="stat-value">{fmt(k.cible, 0)}</div>
              <div className="stat-note">{k.sens === "hausse" ? "Plus élevé = mieux" : "Plus bas = mieux"} · {k.processus_nom}</div></div>
            <div className="card"><div className="stat-label">Prévision à 6 mois</div>
              <div className="stat-value">{fmt(k.prevision.points.at(-1).prevision)}</div>
              <div className="stat-note">Intervalle 80 % : {fmt(k.prevision.points.at(-1).bas80)} – {fmt(k.prevision.points.at(-1).haut80)}</div></div>
            <div className="card"><div className="stat-label">Erreur de prévision (backtest 6 mois)</div>
              <div className="stat-value">{fmt(k.prevision.mape_backtest)} %</div>
              <div className="stat-note">Modèle naïf saisonnier : {fmt(k.prevision.mape_naif_saisonnier)} % (MAPE)</div></div>
          </div>

          <div className="card mt">
            <h2>{k.nom} ({k.unite})</h2>
            <div className="row muted" style={{ gap: 16, marginBottom: 8 }}>
              <span className="row" style={{ gap: 6 }}><i style={{ width: 14, height: 2, background: "var(--s1)" }} />Réel</span>
              <span className="row" style={{ gap: 6 }}><i style={{ width: 14, height: 0, borderTop: "2px dashed var(--s2)" }} />Prévision</span>
              <span className="row" style={{ gap: 6 }}><i style={{ width: 14, height: 10, background: "var(--s2)", opacity: .18 }} />Intervalle 80 %</span>
              <span className="row" style={{ gap: 6 }}><i style={{ width: 10, height: 10, borderRadius: "50%", background: "var(--critical)" }} />Anomalie</span>
              <span className="row" style={{ gap: 6 }}><i style={{ width: 14, height: 0, borderTop: "1px dashed var(--muted)" }} />Cible</span>
            </div>
            <div style={{ height: 340 }}>
              <ResponsiveContainer>
                <ComposedChart data={serie} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="var(--grid)" vertical={false} />
                  <XAxis dataKey="periode" tickFormatter={mois} tick={{ fill: "var(--muted)", fontSize: 11 }} stroke="var(--axis)" minTickGap={24} />
                  <YAxis tick={{ fill: "var(--muted)", fontSize: 11 }} stroke="var(--axis)" width={44} domain={["auto", "auto"]} />
                  <Tooltip content={<Tip fmtLabel={mois} rows={(p) => p.filter((x) => x.dataKey !== "bande" && x.value != null)
                    .map((x) => [{ reel: "Réel", prevision: "Prévision", anomalie: "Anomalie" }[x.dataKey], fmt(x.value), x.color])} />} />
                  <ReferenceLine y={k.cible} stroke="var(--muted)" strokeDasharray="4 4" />
                  <Area dataKey="bande" stroke="none" fill="var(--s2)" fillOpacity={0.18} isAnimationActive={false} />
                  <Line dataKey="reel" stroke="var(--s1)" strokeWidth={2} dot={false} isAnimationActive={false} />
                  <Line dataKey="prevision" stroke="var(--s2)" strokeWidth={2} strokeDasharray="5 4" dot={false} isAnimationActive={false} />
                  <Scatter dataKey="anomalie" fill="var(--critical)" stroke="var(--surface)" strokeWidth={2} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </>
  );
}
