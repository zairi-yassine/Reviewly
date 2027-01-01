"""Stockage du dernier rapport de revue.

Je garde le rapport en mémoire pour l'interface, et je l'écris aussi en
JSON sur disque pour qu'un redémarrage du backend ne fasse pas
disparaître la dernière revue. Je n'utilise pas PostgreSQL ici : un seul
rapport courant ne justifie pas encore une table, et le fichier reste
lisible à la main pendant le développement.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path


_dernier_rapport = None


def _dossier_rapports():
    # Je lis la variable à chaque appel plutôt qu'à l'import : les tests
    # peuvent ainsi pointer vers un dossier temporaire sans recharger le
    # module, et Docker peut monter un volume où il veut.
    defaut = Path(__file__).resolve().parents[2] / "data" / "reports"
    return Path(os.getenv("REVIEWLY_REPORTS_DIR", str(defaut)))


def build_report(source, contexte, mode, erreurs, remarques):
    """Assemble le rapport dans le format que l'interface consomme."""
    resume = {
        "total": len(remarques),
        "critique": 0,
        "eleve": 0,
        "moyen": 0,
        "faible": 0,
        "fichiers": len({r["fichier"] for r in remarques}),
    }
    for remarque in remarques:
        if remarque["severite"] in resume:
            resume[remarque["severite"]] += 1

    return {
        "date": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "mode": mode,
        "contexte": contexte,
        "erreurs": erreurs,
        "resume": resume,
        "remarques": remarques,
    }


def save_report(rapport):
    global _dernier_rapport
    _dernier_rapport = rapport

    dossier = _dossier_rapports()
    dossier.mkdir(parents=True, exist_ok=True)
    cible = dossier / "dernier-rapport.json"

    # J'écris dans un fichier temporaire puis je renomme : si le processus
    # meurt au milieu de l'écriture, l'ancien rapport reste intact au lieu
    # d'un JSON tronqué que plus rien ne peut relire.
    temporaire = dossier / "dernier-rapport.json.tmp"
    temporaire.write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporaire.replace(cible)
    return rapport


def get_latest_report():
    """Rend le dernier rapport, ou None si aucune revue n'a encore tourné."""
    if _dernier_rapport is not None:
        return _dernier_rapport

    cible = _dossier_rapports() / "dernier-rapport.json"
    if not cible.exists():
        return None
    try:
        return json.loads(cible.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        # Un rapport illisible ne doit pas casser l'interface : je le
        # traite comme absent, la prochaine revue le remplacera.
        return None
