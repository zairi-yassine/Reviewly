
import json
import subprocess
import tempfile
from pathlib import Path

from app.services.diff_parser import get_added_lines


def analyze_with_bandit(file):

    filename = file["filename"]
    content = file["content"]
    added_lines = set(get_added_lines(file["patch"]))

    # Correspondance des niveaux de severite
    severity_mapping = {
        "HIGH": "eleve",
        "MEDIUM": "moyen",
        "LOW": "faible"
    }

    remarks = []

    # 1. Creer un fichier Python temporaire
    with tempfile.TemporaryDirectory() as temp_dir:

        file_path = Path(temp_dir) / "source.py"

        file_path.write_text(
            content,
            encoding="utf-8"
        )

        # 2. Executer Bandit
        result = subprocess.run(
            [
                "bandit",
                "-f", "json",
                "-q",
                str(file_path)
            ],
            capture_output=True,
            text=True,
            timeout=60
        )

        # Bandit retourne 1 si des problemes sont detectes
        if result.returncode not in (0, 1):
            raise RuntimeError("Erreur execution Bandit")

        # 3. Lire les resultats JSON
        data = json.loads(result.stdout)

        if data.get("errors"):
            raise RuntimeError("Erreur analyse Bandit")

        # 4. Parcourir les vulnerabilites
        for issue in data.get("results", []):

            line = issue["line_number"]

            # Garder uniquement les lignes ajoutees
            if line not in added_lines:
                continue

            # 5. Normaliser le resultat
            remarks.append({
                "fichier": filename,
                "ligne": line,
                "agent": "securite",
                "severite": severity_mapping.get(
                    issue["issue_severity"],
                    "faible"
                ),
                "message": issue["issue_text"],
                "suggestion": (
                    f"Consulter la regle Bandit "
                    f"{issue['test_id']} : "
                    f"{issue.get('more_info', '')}"
                ),
                "detecte_par": ["bandit"]
            })

    return remarks
