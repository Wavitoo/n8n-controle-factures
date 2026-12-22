"""Faux logiciel comptable et faux modèle de langage, pour essayer le projet sans compte ni clé."""

import json
import os
import re

from fastapi import FastAPI, Header, HTTPException

app = FastAPI()
ecritures: dict[str, dict] = {}
pannes_vues: set[str] = set()


def verifier(authorization: str) -> None:
    if authorization != f"Bearer {os.environ['COMPTA_CLE']}":
        raise HTTPException(401)


@app.post("/compta/ecritures", status_code=201)
def ecrire(corps: dict, authorization: str = Header(""), idempotency_key: str = Header()):
    verifier(authorization)
    # Un numéro qui finit par PANNE échoue une fois : utile pour tester la reprise.
    if corps["numero"].endswith("PANNE") and idempotency_key not in pannes_vues:
        pannes_vues.add(idempotency_key)
        raise HTTPException(503)
    if idempotency_key not in ecritures:
        ecritures[idempotency_key] = {"reference": f"ACH-{len(ecritures) + 1:05d}", **corps}
    return ecritures[idempotency_key]


@app.get("/compta/ecritures")
def lister(authorization: str = Header("")):
    verifier(authorization)
    return list(ecritures.values())


def champ(motif: str, texte: str) -> str | None:
    trouve = re.search(motif, texte, re.I)
    return trouve.group(1).strip() if trouve else None


def nombre(valeur: str | None) -> float | None:
    return float(re.sub(r"[^\d,]", "", valeur).replace(",", ".")) if valeur else None


@app.post("/v1/chat/completions")
def modele(corps: dict):
    """Lecture par expressions régulières de la mise en page « classique » des exemples."""
    texte = corps["messages"][-1]["content"]
    date = champ(r"Date : (\d\d/\d\d/\d{4})", texte)
    lu = {
        "fournisseur": champ(r"<facture>\s*(.+?) SIREN", texte),
        "numero": champ(r"Facture n° (\S+)", texte),
        "date_facture": "-".join(reversed(date.split("/"))) if date else None,
        "total_ht": nombre(champ(r"Total HT ([\d ,]+)", texte)),
        "total_tva": nombre(champ(r"TVA 20 % ([\d ,]+)", texte)),
        "total_ttc": nombre(champ(r"Total TTC ([\d ,]+)", texte)),
    }
    return {"choices": [{"message": {"role": "assistant", "content": json.dumps(lu, ensure_ascii=False)}}]}
