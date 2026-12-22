"""Mesure la lecture des factures d'exemple par le modèle configuré dans .env.

Attention : vide les factures de la base de démonstration avant de commencer.
"""

import json
import subprocess
import time
from pathlib import Path

import httpx

RACINE = Path(__file__).parent.parent
ENV = dict(li.split("=", 1) for li in (RACINE / ".env").read_text("utf-8").splitlines() if li and li[0] != "#")


def sql(requete: str) -> str:
    commande = ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "factures", "-Atqc", requete]
    return subprocess.run(commande, cwd=RACINE, check=True, capture_output=True, text=True, encoding="utf-8").stdout


sql("TRUNCATE factures, relances RESTART IDENTITY CASCADE")
attendus = json.loads((RACINE / "exemples/attendu.json").read_text("utf-8"))
justes = total = 0
durees = []
for fichier, attendu in attendus.items():
    debut = time.perf_counter()
    r = httpx.post(
        f"http://127.0.0.1:{ENV.get('N8N_PORT', 5690)}/webhook/factures",
        headers={"X-Cle": ENV["CLE_WEBHOOK"]},
        files={"facture": (fichier, (RACINE / "exemples" / fichier).read_bytes(), "application/pdf")},
        timeout=180,
    )
    durees.append(time.perf_counter() - debut)
    if r.status_code != 200:
        print(f"{fichier:28} erreur {r.status_code} {r.text}")
        total += len(attendu)
        continue
    r = r.json()
    lu = json.loads(sql(f"SELECT row_to_json(f) FROM factures f WHERE id = {r['id']}"))
    faux = [
        f"{k}: {lu[k]!r} au lieu de {v!r}" for k, v in attendu.items() if str(lu[k]).casefold() != str(v).casefold()
    ]
    justes += len(attendu) - len(faux)
    total += len(attendu)
    print(f"{fichier:28} {r['statut']:11} {durees[-1]:5.1f} s  {'; '.join(faux + r['motifs']) or 'tout juste'}")
print(f"\nChamps justes : {justes}/{total}. Durée médiane : {sorted(durees)[len(durees) // 2]:.1f} s")
