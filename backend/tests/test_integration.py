
import json

import pytest

from unittest.mock import MagicMock, patch

from app.services.integration import prepare_final_remarks


OWNER = "test-owner"
REPO = "reviewly-demo"
PR_NUMBER = 1
COMMIT_SHA = "a" * 40


@pytest.fixture
def remark():

    return {
        "fichier": "app.py",
        "ligne": 10,
        "agent": "securite",
        "severite": "eleve",
        "message": "Utilisation de MD5",
        "suggestion": "Utiliser bcrypt",
        "detecte_par": ["bandit"]
    }


# Fonction pour simplifier les tests
def run_integration(remarks):

    return prepare_final_remarks(
        OWNER,
        REPO,
        PR_NUMBER,
        COMMIT_SHA,
        [],
        remarks
    )


# Test 1 : Mode standalone
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "standalone"
)
def test_standalone_mode(remark):

    result = run_integration([remark])

    assert len(result) == 1
    assert result[0] == remark


# Test 2 : Aucune remarque
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "standalone"
)
def test_empty_remarks():

    result = run_integration([])

    assert result == []


# Test 3 : Plusieurs remarques
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "standalone"
)
def test_multiple_remarks(remark):

    remarks = [
        {**remark, "ligne": 10},
        {**remark, "ligne": 20},
        {**remark, "ligne": 30}
    ]

    result = run_integration(remarks)

    assert len(result) == 3
    assert result == remarks


# Test 4 : Protection des secrets
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "standalone"
)
def test_sanitize_remarks(remark):

    sensitive_remark = {
        **remark,
        "message": "Possible hardcoded password: 'admin123'",
        "suggestion": 'password = "secret123"'
    }

    result = run_integration([sensitive_remark])

    assert "admin123" not in result[0]["message"]

    assert "secret123" not in result[0]["suggestion"]

    assert "[REDACTED]" in result[0]["message"]


# Test 5 : Ne pas modifier les remarques originales
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "standalone"
)
def test_original_remarks_unchanged(remark):

    remark["message"] = (
        "Possible hardcoded password: 'admin123'"
    )

    original = remark.copy()

    result = run_integration([remark])

    assert remark == original

    assert result[0] != original


# Test 6 : Mode integrated (agents + fusion + rapport)
# Je remplace l'ancien test qui attendait un NotImplementedError : le mode
# intégré existe maintenant, je vérifie donc son vrai comportement.
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "integrated"
)
def test_integrated_mode(remark, monkeypatch, tmp_path):

    monkeypatch.setenv("REVIEWLY_REPORTS_DIR", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")

    files = [{
        "filename": "app.py",
        "content": "def f(x):\n    return eval(x)\n",
    }]

    # Je simule la réponse du modèle : les agents n'ont que le cerveau
    # LLM, donc sans cette simulation le test dépendrait du réseau.
    reponse_modele = MagicMock()
    reponse_modele.json.return_value = {
        "choices": [{
            "message": {
                "content": json.dumps({
                    "remarques": [{
                        "fichier": "app.py",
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
        result = prepare_final_remarks(
            OWNER, REPO, PR_NUMBER, COMMIT_SHA, files, [remark]
        )

    messages = [r["message"] for r in result]
    # La remarque statique survit à la fusion...
    assert "Utilisation de MD5" in messages
    # ...et les agents ajoutent la leur, dédupliquée, source LLM.
    assert any("eval" in m for m in messages)
    assert any(
        "agent-securite-llm" in r["detecte_par"] for r in result
    )
    # Le rapport pour l'interface est bien sauvegardé.
    assert (tmp_path / "dernier-rapport.json").exists()


# Test 7 : Mode invalide
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "unknown"
)
def test_invalid_mode(remark):

    with pytest.raises(
        ValueError,
        match="Mode Reviewly invalide"
    ):

        run_integration([remark])


# Test 8 : Mode integrated sans clé OpenAI
# Je vérifie que l'analyse statique continue de fonctionner quand les
# agents LLM ne peuvent pas tourner : leurs erreurs partent dans le
# rapport, les remarques statiques restent publiables.
@patch(
    "app.services.integration.REVIEWLY_MODE",
    "integrated"
)
def test_integrated_sans_cle_garde_le_statique(remark, monkeypatch, tmp_path):

    monkeypatch.setenv("REVIEWLY_REPORTS_DIR", str(tmp_path))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    files = [{
        "filename": "app.py",
        "content": "def f(x):\n    return eval(x)\n",
    }]

    result = prepare_final_remarks(
        OWNER, REPO, PR_NUMBER, COMMIT_SHA, files, [remark]
    )

    assert [r["message"] for r in result] == ["Utilisation de MD5"]

    rapport = json.loads(
        (tmp_path / "dernier-rapport.json").read_text(encoding="utf-8")
    )
    assert rapport["mode"] == "llm"
    assert len(rapport["erreurs"]) == 4
    assert all(
        "OPENAI_API_KEY manquante" in e["erreur"]
        for e in rapport["erreurs"]
    )
