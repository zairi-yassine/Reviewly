
import os

from app.services.sanitizer import sanitize_remarks


REVIEWLY_MODE = os.getenv(
    "REVIEWLY_MODE", "standalone"
).strip().lower()


def prepare_final_remarks(
    owner,
    repo,
    pr_number,
    commit_sha,
    files,
    static_remarks
):

    # Mode autonome : Lot 2 uniquement
    if REVIEWLY_MODE == "standalone":

        print("[Integration] Mode standalone")
        print("[Integration] Analyse statique uniquement")

        return sanitize_remarks(static_remarks)

    # Mode complet : Lot 1 + Lot 2 + Lot 3
    if REVIEWLY_MODE == "integrated":

        # TODO Lot 1 :
        # Transmettre les fichiers aux agents LLM
        # Recuperer les remarques LLM

        # TODO Lot 3 :
        # Agreger les remarques statiques et LLM
        # Supprimer les doublons
        # Stocker le rapport
        # Retourner les remarques finales

        raise NotImplementedError(
            "Integration Lot 1 et Lot 3 non disponible"
        )

    raise ValueError(
        "Mode Reviewly invalide"
    )
