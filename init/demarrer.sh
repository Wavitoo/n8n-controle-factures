#!/bin/sh
# Prépare n8n puis le lance : identifiants depuis l'environnement, import et publication des workflows.
set -eu
umask 077
t=$(mktemp -d)
node - "$t" <<'JS'
const fs = require('fs'), dir = process.argv[2], e = process.env;
const entete = (id, name, nom, value) => ({ id, name, type: 'httpHeaderAuth', data: { name: nom, value } });
fs.writeFileSync(`${dir}/identifiants.json`, JSON.stringify([
  { id: 'pgFactures', name: 'Base factures', type: 'postgres', data: { host: 'postgres', port: 5432, database: 'factures', user: 'factures', password: e.APP_DB_PASSWORD, ssl: 'disable' } },
  entete('cleEntree', 'Clé des webhooks', 'X-Cle', e.CLE_WEBHOOK),
  entete('cleLlm', 'Clé du modèle', 'Authorization', `Bearer ${e.LLM_CLE}`),
  entete('cleCompta', 'Clé de la comptabilité', 'Authorization', `Bearer ${e.COMPTA_CLE}`),
]));
fs.mkdirSync(`${dir}/w`);
for (const f of fs.readdirSync('/workflows').filter((f) => f.endsWith('.json'))) {
  let s = fs.readFileSync(`/workflows/${f}`, 'utf8');
  for (const [k, v] of Object.entries({ __LLM_URL__: e.LLM_URL, __LLM_MODELE__: e.LLM_MODELE, __COMPTA_URL__: e.COMPTA_URL, __URL_PUBLIQUE__: e.URL_PUBLIQUE }))
    s = s.replaceAll(k, () => JSON.stringify(v).slice(1, -1));
  fs.writeFileSync(`${dir}/w/${f}`, s);
}
JS
n8n import:credentials --input="$t/identifiants.json"
n8n import:workflow --separate --input="$t/w"
rm -rf "$t"
for id in receptionFacture validationFacture facturesManquantes; do n8n publish:workflow --id="$id"; done
unset APP_DB_PASSWORD CLE_WEBHOOK LLM_CLE COMPTA_CLE
exec n8n start
