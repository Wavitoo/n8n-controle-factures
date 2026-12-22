import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import pytest

RACINE = Path(__file__).parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
ENV = dict(
    ligne.split("=", 1) for ligne in (RACINE / ".env").read_text("utf-8").splitlines() if ligne and ligne[0] != "#"
)
N8N = f"http://127.0.0.1:{ENV.get('N8N_PORT', 5690)}"
SIMULATEUR = f"http://127.0.0.1:{ENV.get('SIMULATEUR_PORT', 5691)}"


def sql(requete: str) -> str:
    commande = ["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "factures", "-Atqc", requete]
    return subprocess.run(
        commande, cwd=RACINE, check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


@pytest.fixture(scope="session", autouse=True)
def pile():
    """Attend que n8n réponde, puis vide les factures. Refuse de tourner avec un vrai modèle."""
    if "LLM_URL" in ENV or "LLM_URL" in os.environ:
        pytest.exit("Les tests utilisent le simulateur : retirez LLM_URL de .env")
    for _ in range(90):
        try:
            if (
                httpx.get(f"{N8N}/webhook/validation").status_code == 404
                and "Lien invalide" in httpx.get(f"{N8N}/webhook/validation").text
            ):
                break
        except httpx.HTTPError:
            pass
        time.sleep(1)
    else:
        pytest.exit("n8n ne répond pas : docker compose up -d --wait")
    sql("TRUNCATE factures, relances RESTART IDENTITY CASCADE")


@pytest.fixture
def client():
    with httpx.Client(base_url=N8N, headers={"X-Cle": ENV["CLE_WEBHOOK"]}, timeout=30) as c:
        yield c


@pytest.fixture
def numero():
    return "T-" + uuid.uuid4().hex[:10]


@pytest.fixture
def ecritures():
    def lire(numero):
        r = httpx.get(f"{SIMULATEUR}/compta/ecritures", headers={"Authorization": f"Bearer {ENV['COMPTA_CLE']}"})
        return [e for e in r.json() if e["numero"] == numero]

    return lire
