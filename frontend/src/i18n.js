// Interface multilingue (CPS exigence 08) : français / arabe, sens de lecture adapté.
export const T = {
  fr: {
    tableau: "Tableau de bord", processus: "Processus et procédures", risques: "Risques", controles: "Contrôle interne",
    audits: "Audits", gouvernance: "Gouvernance", conformite: "Conformité", evenements: "Incidents et réclamations",
    actions: "Plans d'action", qualite: "Qualité ISO 9001", indicateurs: "Indicateurs", ia: "IA et MLOps",
    administration: "Administration", portail: "Portail investisseur", deconnexion: "Se déconnecter", langue: "العربية",
    soustitre: "Gouvernance, risques, conformité et qualité", notifications: "Notifications",
  },
  ar: {
    tableau: "لوحة القيادة", processus: "المساطر والعمليات", risques: "المخاطر", controles: "المراقبة الداخلية",
    audits: "الافتحاص", gouvernance: "الحكامة", conformite: "المطابقة", evenements: "الحوادث والشكايات",
    actions: "مخططات العمل", qualite: "الجودة إيزو 9001", indicateurs: "المؤشرات", ia: "الذكاء الاصطناعي",
    administration: "الإدارة", portail: "بوابة المستثمر", deconnexion: "تسجيل الخروج", langue: "Français",
    soustitre: "الحكامة والمخاطر والمطابقة والجودة", notifications: "الإشعارات",
  },
};

export function langue() {
  try { return localStorage.getItem("sigu_langue") || "fr"; } catch { return "fr"; }
}
export function changerLangue(l) {
  try { localStorage.setItem("sigu_langue", l); } catch { /* ignore */ }
  document.documentElement.lang = l;
  document.documentElement.dir = l === "ar" ? "rtl" : "ltr";
}
