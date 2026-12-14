// Matrice probabilité × impact : nombre de risques par case, teinte selon la criticité (P × I), libellé du niveau en infobulle.
const teinte = (c) => (c >= 15 ? "var(--critical)" : c >= 10 ? "var(--serious)" : c >= 5 ? "var(--warning)" : "var(--good)");
const niveau = (c) => (c >= 15 ? "critique" : c >= 10 ? "élevé" : c >= 5 ? "modéré" : "faible");

export default function Heatmap({ cases, onClic, selection }) {
  const n = (p, i) => cases.find((c) => c.probabilite === p && c.impact === i)?.nombre || 0;
  return (
    <div>
      <div className="heatmap" role="table" aria-label="Matrice des risques, probabilité en lignes, impact en colonnes">
        {[5, 4, 3, 2, 1].map((p) => [
          <div key={`p${p}`} className="axe">P {p}</div>,
          ...[1, 2, 3, 4, 5].map((i) => {
            const nb = n(p, i), c = p * i, sel = selection && selection.p === p && selection.i === i;
            return (
              <button key={`${p}-${i}`} className="cell" title={`Probabilité ${p} × impact ${i} = ${c} (${niveau(c)}) · ${nb} risque(s)`}
                onClick={() => onClic?.(sel ? null : { p, i })}
                style={{ background: `color-mix(in srgb, ${teinte(c)} ${nb ? 55 : 14}%, transparent)`, border: sel ? "2px solid var(--ink)" : "0", cursor: onClic ? "pointer" : "default" }}>
                {nb || ""}
              </button>
            );
          }),
        ])}
        <div />{[1, 2, 3, 4, 5].map((i) => <div key={`i${i}`} className="axe">I {i}</div>)}
      </div>
      <p className="muted" style={{ marginTop: 8 }}>Probabilité (P) en lignes, impact (I) en colonnes. Criticité P × I : ≥ 15 critique, 10-14 élevé, 5-9 modéré, &lt; 5 faible.</p>
    </div>
  );
}
