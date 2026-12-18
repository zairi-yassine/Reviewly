"""Tests de l'API de démonstration et du dernier rapport.

Je passe par le client de test FastAPI pour vérifier le contrat exact
que l'interface Next.js consomme, pas seulement les fonctions internes.
"""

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
    assert reponse.json()["status"] == "ok"


def test_dernier_rapport_absent(client):
    reponse = client.get("/reports/latest")
    assert reponse.status_code == 404


def test_demo_analyse_et_dernier_rapport(client):
    reponse = client.post("/demo/analyze", json={
        "filename": "exemple.py",
        "code": "def f(x):\n    return eval(x)\n",
    })

    assert reponse.status_code == 200
    rapport = reponse.json()
    assert rapport["source"] == "demo"
    # Sans clé LLM, le rapport doit annoncer le repli, pas le cacher.
    assert rapport["mode"] == "repli"
    assert rapport["resume"]["total"] >= 1
    assert any(
        "eval" in r["message"] for r in rapport["remarques"]
    )

    # Le même rapport doit ensuite être relisible par l'interface.
    relu = client.get("/reports/latest")
    assert relu.status_code == 200
    assert relu.json()["resume"] == rapport["resume"]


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
