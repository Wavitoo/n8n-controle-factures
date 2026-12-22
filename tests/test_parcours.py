"""Tests de bout en bout : ils passent par les vrais workflows n8n et la vraie base."""

from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from conftest import N8N, sql

from exemples import facture

NOM = "Papeterie des Tilleuls"


def envoyer(client, pdf):
    return client.post("/webhook/factures", files={"facture": ("facture.pdf", pdf, "application/pdf")})


def ouvrir(lien):
    return httpx.get(f"{N8N}/webhook/validation?{urlparse(lien).query}", timeout=30)


def decider(lien, decision):
    q = {k: v[0] for k, v in parse_qs(urlparse(lien).query).items()}
    return httpx.post(f"{N8N}/webhook/validation", data={**q, "decision": decision}, timeout=30)


def test_facture_correcte_puis_approuvee(client, numero, ecritures):
    r = envoyer(client, facture(NOM, numero, "2026-11-04", 184.5)).json()
    assert r["statut"] == "a_valider" and r["motifs"] == [] and not r["deja_recue"]

    page = ouvrir(r["validation"])
    assert page.status_code == 200 and numero in page.text and "Approuver" in page.text
    assert ecritures(numero) == [], "ouvrir le lien ne doit rien écrire"

    assert decider(r["validation"], "approuver").status_code == 200
    (ecriture,) = ecritures(numero)
    assert (ecriture["total_ht"], ecriture["total_ttc"]) == (184.5, 221.4)
    assert (
        sql(f"SELECT statut, reference_compta FROM factures WHERE id = {r['id']}")
        == f"comptabilisee|{ecriture['reference']}"
    )


def test_deux_clics_ne_font_qu_une_ecriture(client, numero, ecritures):
    lien = envoyer(client, facture(NOM, numero, "2026-10-04", 71)).json()["validation"]
    with ThreadPoolExecutor(4) as p:
        codes = sorted(r.status_code for r in p.map(lambda _: decider(lien, "approuver"), range(4)))
    assert codes == [200, 409, 409, 409]
    assert len(ecritures(numero)) == 1


def test_refus(client, numero, ecritures):
    lien = envoyer(client, facture(NOM, numero, "2026-09-04", 72)).json()["validation"]
    assert decider(lien, "refuser").status_code == 200
    assert decider(lien, "approuver").status_code == 409
    assert ecritures(numero) == []


def test_meme_fichier_deux_fois(client, numero):
    pdf = facture(NOM, numero, "2026-08-04", 73)
    premier, second = envoyer(client, pdf).json(), envoyer(client, pdf).json()
    assert second["deja_recue"] and second["id"] == premier["id"]


def test_doublon_meme_numero_ecrit_autrement(client, numero):
    premier = envoyer(client, facture(NOM, numero, "2026-07-04", 74)).json()
    second = envoyer(client, facture(NOM, numero.replace("-", "/").lower(), "2026-07-05", 74)).json()
    assert second["statut"] == "doublon" and second["doublon_de"] == premier["id"]
    assert second["validation"] is None


def test_envois_simultanes(client, numero):
    pdfs = [facture(NOM, numero, "2026-06-04", 75, note=f"copie {i}") for i in range(4)]
    with ThreadPoolExecutor(4) as p:
        statuts = sorted(r.json()["statut"] for r in p.map(lambda pdf: envoyer(client, pdf), pdfs))
    assert statuts == ["a_valider", "doublon", "doublon", "doublon"]


def test_meme_montant_proche_est_signale(client, numero):
    envoyer(client, facture(NOM, numero, "2026-05-04", 76))
    r = envoyer(client, facture(NOM, numero + "B", "2026-05-08", 76)).json()
    assert r["statut"] == "a_valider" and "même montant" in r["motifs"][0]


def test_plusieurs_fournisseurs_connus(client, numero):
    r = envoyer(client, facture(NOM, numero, "2026-04-04", 77, note="Sous-traitant : SIRET 00000004200017")).json()
    assert r["statut"] == "a_corriger" and "plusieurs fournisseurs possibles" in r["motifs"]


@pytest.mark.parametrize(
    ("modifs", "motif"),
    [
        ({"ttc": 999.0}, "HT + TVA ne donne pas le TTC"),
        ({"siren": "123456789"}, "SIREN absent ou invalide"),
        ({"siren": "000000067"}, "fournisseur inconnu"),
        ({"date": "2026-02-31"}, "date absente ou invalide"),
    ],
)
def test_facture_a_corriger(client, numero, modifs, motif):
    champs = {"date": "2026-04-04", "ht": 77, **modifs}
    r = envoyer(client, facture(NOM, numero, **champs)).json()
    assert r["statut"] == "a_corriger" and motif in r["motifs"] and r["validation"] is None


def test_panne_de_la_comptabilite_puis_reprise(client, numero, ecritures):
    numero += "PANNE"
    lien = envoyer(client, facture(NOM, numero, "2026-03-04", 78)).json()["validation"]
    assert decider(lien, "approuver").status_code == 502
    assert ecritures(numero) == []
    assert decider(lien, "approuver").status_code == 200
    assert len(ecritures(numero)) == 1


def test_texte_du_document_est_echappe(client, numero):
    numero += "<img/src=x>"
    r = envoyer(client, facture(NOM, numero, "2026-02-04", 79)).json()
    assert "<img" not in ouvrir(r["validation"]).text


def test_acces_refuses(client, numero):
    pdf = facture(NOM, numero, "2026-01-04", 80)
    assert httpx.post(f"{N8N}/webhook/factures", files={"facture": pdf}).status_code == 403
    assert httpx.get(f"{N8N}/webhook/manquantes").status_code == 403
    lien = envoyer(client, pdf).json()["validation"]
    faux = lien[:-4] + ("0000" if lien[-4:] != "0000" else "1111")
    assert ouvrir(faux).status_code == 404
    assert decider(faux, "approuver").status_code == 409


def test_fichier_illisible_ou_absent(client):
    assert envoyer(client, b"pas un pdf").status_code == 422
    assert client.post("/webhook/factures", json={}).status_code == 422


def test_factures_manquantes(client, numero):
    envoyer(client, facture("Telecom Rivage", numero, "2025-03-02", 49.9))
    absents = client.get("/webhook/manquantes", params={"mois": "2025-03"}).json()
    assert [a["fournisseur"] for a in absents] == ["Bureaux du Canal", "Énergie Clairval"]
    client.get("/webhook/manquantes", params={"mois": "2025-03"})
    assert sql("SELECT count(*), min(statut) FROM relances WHERE mois = '2025-03'") == "2|brouillon"
