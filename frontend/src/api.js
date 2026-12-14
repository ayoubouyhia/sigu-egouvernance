const BASE = "/api/v1";

export function getSession() {
  try { return JSON.parse(localStorage.getItem("sigu_session")); } catch { return null; }
}
export function setSession(s) {
  try { s ? localStorage.setItem("sigu_session", JSON.stringify(s)) : localStorage.removeItem("sigu_session"); } catch { /* stockage indisponible */ }
}
export function peut(module, action = "CONSULTER") {
  return (getSession()?.utilisateur?.permissions?.[module] || []).includes(action);
}

async function brut(path, { method = "GET", body, form } = {}) {
  const s = getSession();
  const headers = s ? { Authorization: `Bearer ${s.access_token}` } : {};
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(BASE + path, { method, headers, body: form || (body ? JSON.stringify(body) : undefined) });
  if (res.status === 401 && s) { setSession(null); window.location.href = "/login"; }
  return res;
}

export async function api(path, opts) {
  const res = await brut(path, opts);
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((e) => `${e.loc?.at(-1)} : ${e.msg}`).join(" · ") : `Erreur ${res.status}`);
  }
  return data;
}

export async function telecharger(path, nom) {
  const res = await brut(path);
  if (!res.ok) throw new Error(`Export refusé (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: nom });
  a.click();
  URL.revokeObjectURL(url);
}

export const fmt = (v, d = 1) => (v == null ? "–" : Number(v).toLocaleString("fr-FR", { maximumFractionDigits: d }));
export const pct = (v, d = 0) => (v == null ? "–" : `${fmt(v * 100, d)} %`);
export const jour = (iso) => (iso ? new Date(iso).toLocaleDateString("fr-FR") : "–");
