"""Tests de l'API de démonstration et du dernier rapport.

Je passe par le client de test FastAPI pour vérifier le contrat exact
que l'interface Next.js consomme, pas seulement les fonctions internes.
L'appel OpenAI est simulé : aucun test ne dépend du réseau ni d'une
vraie clé.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import reports


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("REVIEWLY_REPORTS_DIR", str(tmp_path))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    # Je repars d'un état propre : sans cela, un rapport laissé par un
    # autre test ferait passer le test du 404 pour de mauvaises raisons.
    monkeypatch.setattr(reports, "_dernier_rapport", None)
    return TestClient(app)


def test_health(client):
    reponse = client.get("/health")
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["status"] == "ok"
    assert corps["agents"] == "llm"
    # Je signale l'absence de clé sans jamais exposer sa valeur.
    assert corps["cle_openai_presente"] is False


def test_dernier_rapport_absent(client):
    reponse = client.get("/reports/latest")
    assert reponse.status_code == 404


def test_demo_sans_cle_erreurs_explicites(client):
    # Sans clé, le rapport ne doit pas être un vide silencieux : zéro
    # remarque d'agent, et une erreur claire par agent pour l'interface.
    reponse = client.post("/demo/analyze", json={
        "filename": "exemple.py",
        "code": "def f(x):\n    return eval(x)\n",
    })

    assert reponse.status_code == 200
    rapport = reponse.json()
    assert rapport["source"] == "demo"
    assert rapport["mode"] == "llm"
    assert rapport["resume"]["total"] == 0
    assert rapport["remarques"] == []
    assert len(rapport["erreurs"]) == 4
    assert all(
        "OPENAI_API_KEY manquante" in erreur["erreur"]
        for erreur in rapport["erreurs"]
    )

    # Le même rapport doit ensuite être relisible par l'interface.
    relu = client.get("/reports/latest")
    assert relu.status_code == 200
    assert relu.json()["erreurs"] == rapport["erreurs"]


def test_demo_avec_cle_remarques_llm(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")

    reponse_modele = MagicMock()
    reponse_modele.json.return_value = {
        "choices": [{
            "message": {
                "content": json.dumps({
                    "remarques": [{
                        "fichier": "exemple.py",
                        "ligne": 2,
                        "severite": "critique",
                        "message": "eval sur entrée externe",
                        "suggestion": "ast.literal_eval",
                    }]
                })
            }
        }]
    }
    reponse_modele.raise_for_status.return_value = None

    with patch(
        "app.services.agents.requests.post",
        return_value=reponse_modele,
    ):
        reponse = client.post("/demo/analyze", json={
            "filename": "exemple.py",
            "code": "def f(x):\n    return eval(x)\n",
        })

    assert reponse.status_code == 200
    rapport = reponse.json()
    assert rapport["mode"] == "llm"
    assert rapport["erreurs"] == []
    # Les quatre agents rendent la même remarque simulée, la
    # déduplication n'en garde qu'une, avec ses quatre sources.
    assert rapport["resume"]["total"] == 1
    assert len(rapport["remarques"][0]["detecte_par"]) == 4


def test_demo_refuse_un_fichier_non_python(client):
    reponse = client.post("/demo/analyze", json={
        "filename": "notes.txt",
        "code": "print('bonjour')",
    })
    assert reponse.status_code == 400


def test_demo_refuse_un_code_vide(client):
    reponse = client.post("/demo/analyze", json={
        "filename": "exemple.py",
        "code": "   ",
    })
    assert reponse.status_code == 400
