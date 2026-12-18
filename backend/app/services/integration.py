"""Point de jonction entre les trois lots.

Le Lot 2 produit les remarques statiques, le Lot 1 ajoute celles des
agents, et je fusionne le tout ici avant publication et sauvegarde du
rapport pour l'interface du Lot 3.
"""

import os

from app.services.aggregation import aggregate_remarks
from app.services.orchestrator import run_agents
from app.services.reports import build_report, save_report
from app.services.sanitizer import sanitize_remarks


# Je mets "integrated" par défaut parce que c'est le comportement complet
# du produit ; "standalone" reste disponible pour isoler le Lot 2 quand
# je débogue le webhook sans les agents.
REVIEWLY_MODE = os.getenv(
    "REVIEWLY_MODE", "integrated"
).strip().lower()


def prepare_final_remarks(
    owner,
    repo,
    pr_number,
    commit_sha,
    files,
    static_remarks
):
    # Mode autonome : Lot 2 uniquement, comportement historique inchangé.
    if REVIEWLY_MODE == "standalone":
        print("[Integration] Mode standalone")
        print("[Integration] Analyse statique uniquement")
        return sanitize_remarks(static_remarks)

    # Mode complet : agents en parallèle, fusion, rapport pour l'interface.
    if REVIEWLY_MODE == "integrated":
        resultat_agents = run_agents(files)

        finales = aggregate_remarks(
            list(static_remarks) + resultat_agents["remarques"]
        )
        # Je nettoie après la fusion, une seule fois, pour qu'aucune
        # source (statique ou agent) ne puisse publier un secret par
        # accident dans un commentaire ou dans le rapport.
        finales = sanitize_remarks(finales)

        rapport = build_report(
            source="webhook",
            contexte={
                "owner": owner,
                "repo": repo,
                "pull_request": pr_number,
                "commit": commit_sha,
            },
            mode=resultat_agents["mode"],
            erreurs=resultat_agents["erreurs"],
            remarques=finales,
        )
        save_report(rapport)

        print(
            f"[Integration] Mode integrated ({resultat_agents['mode']}) : "
            f"{len(finales)} remarque(s) après déduplication"
        )
        return finales

    raise ValueError(
        "Mode Reviewly invalide"
    )
