"""Tests des quatre agents LLM, de leur isolation et de la déduplication.

Je simule l'appel HTTP vers OpenAI : aucun test ne doit dépendre du
réseau, d'une vraie clé ou d'un quota. Je couvre le succès, les remarques
invalides rejetées, la clé absente et les échecs d'appel, parce que ce
sont les chemins que l'utilisateur verra réellement.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
import requests

from app.services.agents import ErreurAgent, run_agent
from app.services.aggregation import aggregate_remarks
from app.services.orchestrator import run_agents


CODE_FAUTIF = '''import requests

API_KEY = "valeur-secrete-en-dur"


def calculer(expression):
    return eval(expression)
'''


@pytest.fixture
def fichiers():
    return [{"filename": "exemple.py", "content": CODE_FAUTIF}]


@pytest.fixture(autouse=True)
def sans_cle_llm(monkeypatch):
    # Je pars sans clé par défaut : chaque test qui en veut une la pose
    # explicitement, pour ne jamais dépendre de l'environnement réel.
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def _reponse_llm_simulee(remarques):
    reponse = MagicMock()
    reponse.json.return_value = {
        "choices": [{
            "message": {"content": json.dumps({"remarques": remarques})}
        }]
    }
    reponse.raise_for_status.return_value = None
    return reponse


def _remarque_modele(message="eval sur entrée externe"):
    return {
        "fichier": "exemple.py", "ligne": 7, "severite": "critique",
        "message": message, "suggestion": "ast.literal_eval",
    }


def test_sans_cle_erreur_claire_sans_remarque(fichiers):
    # Sans clé, je veux une erreur explicite, pas des remarques inventées
    # par un autre mécanisme : l'interface doit pouvoir dire quoi corriger.
    with pytest.raises(ErreurAgent, match="OPENAI_API_KEY manquante"):
        run_agent("securite", fichiers)


def test_sans_cle_les_quatre_erreurs_sont_collectees(fichiers):
    resultat = run_agents(fichiers)
    assert resultat["mode"] == "llm"
    assert resultat["remarques"] == []
    assert {e["agent"] for e in resultat["erreurs"]} == {
        "securite", "qualite", "performance", "tests",
    }
    assert all(
        "OPENAI_API_KEY manquante" in e["erreur"]
        for e in resultat["erreurs"]
    )


def test_llm_succes_remarques_au_bon_format(fichiers, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")

    with patch(
        "app.services.agents.requests.post",
        return_value=_reponse_llm_simulee([_remarque_modele()]),
    ) as post:
        resultat = run_agent("securite", fichiers)

    assert len(resultat["remarques"]) == 1
    remarque = resultat["remarques"][0]
    assert remarque["agent"] == "securite"
    assert remarque["detecte_par"] == ["agent-securite-llm"]
    # Je vérifie que la clé part bien dans l'en-tête, et le modèle par défaut.
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer cle-de-test"
    assert post.call_args.kwargs["json"]["model"] == "gpt-4o-mini"


def test_code_envoye_avec_lignes_numerotees(fichiers, monkeypatch):
    # Je vérifie que chaque ligne part numérotée : sans numéros, le modèle
    # compte lui-même et les commentaires se décalent par rapport au code.
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")

    with patch(
        "app.services.agents.requests.post",
        return_value=_reponse_llm_simulee([_remarque_modele()]),
    ) as post:
        run_agent("securite", fichiers)

    messages = post.call_args.kwargs["json"]["messages"]
    assert "numéro affiché" in messages[0]["content"]
    assert "1 | import requests" in messages[1]["content"]
    assert '3 | API_KEY = "valeur-secrete-en-dur"' in messages[1]["content"]
    assert "7 |     return eval(expression)" in messages[1]["content"]


def test_llm_reponse_validee_et_filtree(fichiers, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")
    remarques_modele = [
        _remarque_modele(),
        # Je glisse trois remarques invalides : ligne hors bornes,
        # sévérité inconnue, fichier inventé. Aucune ne doit passer.
        {
            "fichier": "exemple.py", "ligne": 9999, "severite": "eleve",
            "message": "ligne inventée", "suggestion": "rien",
        },
        {
            "fichier": "exemple.py", "ligne": 7, "severite": "urgent",
            "message": "sévérité inconnue", "suggestion": "rien",
        },
        {
            "fichier": "fantome.py", "ligne": 1, "severite": "eleve",
            "message": "fichier inventé", "suggestion": "rien",
        },
    ]

    with patch(
        "app.services.agents.requests.post",
        return_value=_reponse_llm_simulee(remarques_modele),
    ):
        resultat = run_agent("securite", fichiers)

    assert len(resultat["remarques"]) == 1


def test_llm_echec_http_erreur_claire(fichiers, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")
    reponse = MagicMock()
    reponse.status_code = 429
    erreur = requests.HTTPError(response=reponse)

    with patch(
        "app.services.agents.requests.post",
        side_effect=erreur,
    ):
        with pytest.raises(ErreurAgent, match="HTTP 429"):
            run_agent("securite", fichiers)


def test_llm_reseau_coupe_erreur_claire(fichiers, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")

    with patch(
        "app.services.agents.requests.post",
        side_effect=requests.ConnectionError("réseau coupé"),
    ):
        with pytest.raises(ErreurAgent, match="problème de réseau"):
            run_agent("securite", fichiers)


def test_isolation_un_agent_en_echec(fichiers, monkeypatch):
    # Je simule un échec réseau pour le seul agent qualité, en lisant la
    # consigne envoyée au modèle : les trois autres doivent quand même
    # rendre leurs remarques, et l'erreur doit apparaître dans le résultat.
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")

    def post_simule(url, headers=None, json=None, timeout=None):
        consigne = json["messages"][0]["content"]
        if "agent qualite" in consigne:
            raise requests.ConnectionError("réseau coupé")
        return _reponse_llm_simulee([_remarque_modele()])

    with patch(
        "app.services.agents.requests.post",
        side_effect=post_simule,
    ):
        resultat = run_agents(fichiers)

    assert resultat["mode"] == "llm"
    assert len(resultat["erreurs"]) == 1
    assert resultat["erreurs"][0]["agent"] == "qualite"
    assert "réseau" in resultat["erreurs"][0]["erreur"]
    agents_presents = {r["agent"] for r in resultat["remarques"]}
    assert agents_presents == {"securite", "performance", "tests"}


def test_deduplication_garde_severite_et_sources():
    remarques = [
        {
            "fichier": "app.py", "ligne": 3, "agent": "securite",
            "severite": "moyen", "message": "Utilisation de MD5 !",
            "suggestion": "SHA256", "detecte_par": ["bandit"],
        },
        {
            "fichier": "app.py", "ligne": 3, "agent": "securite",
            "severite": "eleve", "message": "utilisation de md5",
            "suggestion": "bcrypt pour les mots de passe",
            "detecte_par": ["agent-securite-llm"],
        },
        {
            "fichier": "app.py", "ligne": 9, "agent": "qualite",
            "severite": "faible", "message": "print de débogage",
            "suggestion": "logging", "detecte_par": ["agent-qualite-llm"],
        },
    ]

    resultat = aggregate_remarks(remarques)

    assert len(resultat) == 2
    # La plus sévère passe en premier et garde ses deux sources.
    assert resultat[0]["severite"] == "eleve"
    assert resultat[0]["suggestion"] == "bcrypt pour les mots de passe"
    assert resultat[0]["detecte_par"] == ["bandit", "agent-securite-llm"]
