// Contrôle de la lecture faite par le modèle. Aucun calcul n'est confié à l'IA :
// elle recopie des champs, ce code vérifie qu'ils existent dans le document et qu'ils sont cohérents.
const source = $('Empreinte').first().json;
const motifs = [];
let lu = {};
try {
  lu = JSON.parse($input.first().json.choices[0].message.content);
  if (lu === null || typeof lu !== 'object' || Array.isArray(lu)) throw new Error('objet attendu');
} catch {
  lu = {};
  motifs.push('réponse du modèle illisible');
}

const compact = (s) => String(s ?? '').replace(/[^a-zA-Z0-9]/g, '').toUpperCase();
const texte = compact(source.texte);
const chaine = (v) => (typeof v === 'string' && v.trim() ? v.trim() : null);
const montant = (v) => (typeof v === 'number' && Number.isFinite(v) && v >= 0 && v < 1e9 ? Math.round(v * 100) / 100 : null);

const cleSiren = (s) => [...s].reverse().reduce((total, c, i) => {
  const d = Number(c) * (i % 2 ? 2 : 1);
  return total + (d > 9 ? d - 9 : d);
}, 0) % 10 === 0;

// Le SIREN est cherché par le code, pas par le modèle : 9 chiffres (ou 14 pour un SIRET) avec une clé valide.
// La base garde ensuite celui d'un fournisseur connu, ce qui écarte le SIREN du client.
const sirens = [...new Set([...source.texte.matchAll(/(?<!\d)\d{3} ?\d{3} ?\d{3}(?: ?\d{5})?(?!\d)/g)]
  .map((m) => compact(m[0]).slice(0, 9)).filter(cleSiren))];
if (!sirens.length) motifs.push('SIREN absent ou invalide');

let numero = chaine(lu.numero);
if (!numero) motifs.push('numéro de facture absent');
else if (!texte.includes(compact(numero))) { motifs.push('numéro absent du document'); numero = null; }

let date = chaine(lu.date_facture);
const jour = date && /^\d{4}-\d{2}-\d{2}$/.test(date) ? new Date(date + 'T00:00:00Z') : null;
if (!jour || Number.isNaN(jour.getTime()) || jour.toISOString().slice(0, 10) !== date) {
  motifs.push('date absente ou invalide');
  date = null;
}

const ht = montant(lu.total_ht), tva = montant(lu.total_tva), ttc = montant(lu.total_ttc);
if (ht === null || tva === null || ttc === null) motifs.push('montant absent');
else if (Math.abs(ht + tva - ttc) > 0.02) motifs.push('HT + TVA ne donne pas le TTC');

return [{ json: {
  empreinte: source.empreinte, sirens, fournisseur: chaine(lu.fournisseur), numero,
  date_facture: date, total_ht: ht, total_tva: tva, total_ttc: ttc, motifs,
} }];
