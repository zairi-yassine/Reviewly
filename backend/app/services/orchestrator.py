"""Orchestration LangGraph des quatre agents.

Je modélise la revue comme un graphe : un point de départ, quatre nœuds
en parallèle (un par agent), puis la fin. LangGraph lance les nœuds
indépendants en même temps, ce qui compte parce que chaque agent appelle
le LLM : quatre appels de quelques secondes en parallèle plutôt qu'en
file indienne.
"""

from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.agents import AGENTS, ErreurAgent, run_agent


class EtatAnalyse(TypedDict):
    # Je déclare les listes avec le réducteur "add" parce que les quatre
    # nœuds écrivent en même temps : sans réducteur, LangGraph refuserait
    # deux écritures concurrentes sur la même clé, ou la dernière
    # écraserait les remarques des autres agents.
    fichiers: list
    remarques: Annotated[list, add]
    erreurs: Annotated[list, add]


def _noeud_agent(agent):
    def noeud(etat):
        # J'isole chaque agent dans son nœud : si l'un échoue (clé
        # manquante, réseau, quota), je collecte son erreur dans le
        # rapport et les trois autres rendent quand même leurs remarques.
        # Une revue partielle et expliquée vaut mieux que pas de revue,
        # et surtout mieux qu'un rapport vide sans raison.
        try:
            resultat = run_agent(agent, etat["fichiers"])
            return {"remarques": resultat["remarques"]}
        except ErreurAgent as erreur:
            # Le message est déjà rédigé pour l'utilisateur, je le copie
            # tel quel dans le rapport.
            return {"erreurs": [{"agent": agent, "erreur": str(erreur)}]}
        except Exception as erreur:
            return {
                "erreurs": [{"agent": agent, "erreur": type(erreur).__name__}]
            }

    return noeud


def _construire_graphe():
    graphe = StateGraph(EtatAnalyse)
    for agent in AGENTS:
        graphe.add_node(agent, _noeud_agent(agent))
        # Fan-out puis fan-in : chaque agent part du même état initial et
        # rejoint directement la fin, sans dépendre des autres.
        graphe.add_edge(START, agent)
        graphe.add_edge(agent, END)
    return graphe.compile()


# Je compile le graphe une seule fois au premier usage : le reconstruire à
# chaque revue ajouterait un coût fixe pour un graphe qui ne change jamais.
_graphe = None


def run_agents(files):
    """Lance les quatre agents LLM en parallèle sur les fichiers donnés.

    Je rends les remarques, les erreurs collectées par agent, et le mode
    "llm" : c'est le seul cerveau des agents, le rapport l'annonce donc
    tel quel, et les erreurs disent pourquoi un agent n'a rien rendu.
    """
    global _graphe
    if _graphe is None:
        _graphe = _construire_graphe()

    etat = _graphe.invoke({
        "fichiers": files,
        "remarques": [],
        "erreurs": [],
    })

    return {
        "remarques": etat["remarques"],
        "erreurs": etat["erreurs"],
        "mode": "llm",
    }
