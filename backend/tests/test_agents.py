"""Tests des quatre agents, de leur isolation et de la déduplication.

Je teste le repli par règles sans clé LLM : c'est le chemin qui tournera
en démonstration si la clé manque, donc c'est lui qui doit être fiable.
Le chemin LLM est testé avec une réponse simulée, jamais avec un vrai
appel réseau.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
import requests

from app.services.agents import run_agent
from app.services.aggregation import aggregate_remarks
from app.services.orchestrator import run_agents


CODE_FAUTIF = '''import hashlib
import requests

API_KEY = "valeur-secrete-en-dur"


def calculer(expression):
    return eval(expression)


def recuperer(url):
    try:
        reponse = requests.get(url)
        return reponse.text
    except:
        print("erreur")
        return ""


def matrice(lignes, colonnes):
    resultat = ""
    for i in range(lignes):
        for j in range(colonnes):
            resultat += str(i * j)
    return resultat
'''


@pytest.fixture
def fichiers():
    return [{"filename": "exemple.py", "content": CODE_FAUTIF}]


@pytest.fixture(autouse=True)
def sans_cle_llm(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def messages(resultat):
    return " | ".join(r["message"] for r in resultat["remarques"])


def test_agent_securite_repli(fichiers):
    resultat = run_agent("securite", fichiers)
    assert resultat["mode"] == "repli"
    assert "eval" in messages(resultat)
    assert "Secret en dur" in messages(resultat)
    assert all(
        r["detecte_par"] == ["agent-securite-regles"]
        for r in resultat["remarques"]
    )


def test_agent_qualite_repli(fichiers):
    resultat = run_agent("qualite", fichiers)
    assert resultat["mode"] == "repli"
    assert "except nu" in messages(resultat)
    assert "print" in messages(resultat)


def test_agent_performance_repli(fichiers):
    resultat = run_agent("performance", fichiers)
    assert resultat["mode"] == "repli"
    assert "Boucle imbriquée" in messages(resultat)
    assert "sans timeout" in messages(resultat)


def test_agent_tests_repli(fichiers):
    resultat = run_agent("tests", fichiers)
    assert resultat["mode"] == "repli"
    assert "calculer" in messages(resultat)
    assert all(r["severite"] == "faible" for r in resultat["remarques"])


def test_agent_tests_satisfait_si_test_present():
    fichiers = [
        {"filename": "calcul.py", "content": "def addition(a, b):\n    return a + b\n"},
        {
            "filename": "test_calcul.py",
            "content": "def test_addition():\n    assert addition(1, 2) == 3\n",
        },
    ]
    resultat = run_agent("tests", fichiers)
    assert resultat["remarques"] == []


def test_isolation_un_agent_plante(fichiers):
    # Je simule un agent qui lève : les trois autres doivent quand même
    # rendre leurs remarques, et l'erreur doit apparaître dans le résultat.
    vrai_run_agent = run_agent

    def run_agent_fragile(agent, files):
        if agent == "qualite":
            raise RuntimeError("panne simulée")
        return vrai_run_agent(agent, files)

    with patch(
        "app.services.orchestrator.run_agent",
        side_effect=run_agent_fragile,
    ):
        resultat = run_agents(fichiers)

    assert resultat["erreurs"] == [
        {"agent": "qualite", "erreur": "RuntimeError"}
    ]
    agents_presents = {r["agent"] for r in resultat["remarques"]}
    assert "securite" in agents_presents
    assert "qualite" not in agents_presents
    assert resultat["mode"] == "repli"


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
            "detecte_par": ["agent-securite-regles"],
        },
        {
            "fichier": "app.py", "ligne": 9, "agent": "qualite",
            "severite": "faible", "message": "print de débogage",
            "suggestion": "logging", "detecte_par": ["agent-qualite-regles"],
        },
    ]

    resultat = aggregate_remarks(remarques)

    assert len(resultat) == 2
    # La plus sévère passe en premier et garde ses deux sources.
    assert resultat[0]["severite"] == "eleve"
    assert resultat[0]["suggestion"] == "bcrypt pour les mots de passe"
    assert resultat[0]["detecte_par"] == ["bandit", "agent-securite-regles"]


def _reponse_llm_simulee(remarques):
    reponse = MagicMock()
    reponse.json.return_value = {
        "choices": [{
            "message": {"content": json.dumps({"remarques": remarques})}
        }]
    }
    reponse.raise_for_status.return_value = None
    return reponse


def test_llm_reponse_validee_et_filtree(fichiers, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")
    remarques_modele = [
        {
            "fichier": "exemple.py", "ligne": 8, "severite": "critique",
            "message": "eval sur entrée externe",
            "suggestion": "ast.literal_eval",
        },
        # Je glisse trois remarques invalides : ligne hors bornes,
        # sévérité inconnue, fichier inventé. Aucune ne doit passer.
        {
            "fichier": "exemple.py", "ligne": 9999, "severite": "eleve",
            "message": "ligne inventée", "suggestion": "rien",
        },
        {
            "fichier": "exemple.py", "ligne": 8, "severite": "urgent",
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

    assert resultat["mode"] == "llm"
    assert len(resultat["remarques"]) == 1
    assert resultat["remarques"][0]["detecte_par"] == ["agent-securite-llm"]


def test_llm_en_panne_retombe_sur_les_regles(fichiers, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "cle-de-test")

    with patch(
        "app.services.agents.requests.post",
        side_effect=requests.ConnectionError("réseau coupé"),
    ):
        resultat = run_agent("securite", fichiers)

    # Le mode dit honnêtement que ce sont les règles qui ont répondu.
    assert resultat["mode"] == "repli"
    assert "eval" in messages(resultat)
