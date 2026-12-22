// Page de validation. Ouvrir le lien ne change rien : seul l'envoi du formulaire décide.
// Les champs viennent d'un document externe, ils sont donc tous échappés.
const f = $input.first().json;
const e = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const page = (corps) => `<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Validation de facture</title><style>body{font:16px system-ui;max-width:34rem;margin:3rem auto;padding:0 1rem;color:#1c2430}
td{padding:.35rem 1rem .35rem 0}button{font:inherit;padding:.6rem 1.2rem;margin-right:.6rem;border:1px solid #1c2430;border-radius:6px;background:#fff}
button.oui{background:#14532d;color:#fff;border-color:#14532d}.alerte{background:#fef3c7;padding:.6rem;border-radius:6px}</style>${corps}</html>`;
if (!f.id) return [{ json: { code: 404, html: page('<h1>Lien invalide</h1>') } }];
const euros = (v) => Number(v).toLocaleString('fr-FR', { style: 'currency', currency: 'EUR' });
const alertes = (f.motifs || []).map((m) => `<p class="alerte">${e(m)}</p>`).join('');
const ouverte = ['a_valider', 'erreur_envoi'].includes(f.statut);
const bouton = (v, texte, classe) => `<button class="${classe}" name="decision" value="${v}">${texte}</button>`;
return [{ json: { code: 200, html: page(`<h1>Facture ${e(f.numero)}</h1>${alertes}
<table><tr><td>Fournisseur</td><td>${e(f.fournisseur)}</td></tr><tr><td>SIREN</td><td>${e(f.siren)}</td></tr>
<tr><td>Date</td><td>${e(f.date_facture)}</td></tr><tr><td>HT</td><td>${euros(f.total_ht)}</td></tr>
<tr><td>TVA</td><td>${euros(f.total_tva)}</td></tr><tr><td>TTC</td><td><strong>${euros(f.total_ttc)}</strong></td></tr></table>
${ouverte ? `<form method="post"><input type="hidden" name="id" value="${e(f.id)}"><input type="hidden" name="jeton" value="${e(f.jeton)}">
<p>${bouton('approuver', 'Approuver et comptabiliser', 'oui')}${bouton('refuser', 'Refuser', '')}</p></form>`
  : `<p>Déjà traitée : ${e(f.statut)}.</p>`}`) } }];
