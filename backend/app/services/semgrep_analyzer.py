
import json
import subprocess
import tempfile
from pathlib import Path

from app.services.diff_parser import get_added_lines


def analyze_with_semgrep(file):

    filename = file["filename"]
    content = file["content"]
    added_lines = set(get_added_lines(file["patch"]))

    severity_mapping = {
        "ERROR": "eleve",
        "WARNING": "moyen",
        "INFO": "faible",
        "CRITICAL": "critique",
        "HIGH": "eleve",
        "MEDIUM": "moyen",
        "LOW": "faible"
    }

    remarks = []

    # 1. Creer un fichier temporaire
    with tempfile.TemporaryDirectory() as temp_dir:

        file_path = Path(temp_dir) / "source.py"

        file_path.write_text(
            content,
            encoding="utf-8"
        )

        # 2. Executer Semgrep
        result = subprocess.run(
            [
                "semgrep",
                "scan",
                "--config", "p/python",
                "--json",
                "--quiet",
                "--metrics=off",
                "--jobs", "1",#Limiter le parallélisme pour économiser la RAM
                "--no-git-ignore",
                str(file_path)
            ],
            capture_output=True,
            text=True,
            timeout=120 #Limiter l'exécution à 120 secondes.
        )

        # 3. Verifier le resultat
        if result.returncode != 0:
            raise RuntimeError(
                f"Erreur Semgrep : {result.stderr}"
            )

        data = json.loads(result.stdout)

        if data.get("errors"):
            raise RuntimeError("Erreur analyse Semgrep")

        # 4. Parcourir les problemes detectes
        for issue in data.get("results", []):

            start_line = issue["start"]["line"]
            end_line = issue["end"]["line"]

            # Garder les lignes concernees par la PR
            matching_lines = sorted(
                added_lines.intersection(
                    range(start_line, end_line + 1)
                )
            )

            if not matching_lines:
                continue

            extra = issue["extra"]

            # 5. Normaliser le resultat
            remarks.append({
                "fichier": filename,
                "ligne": matching_lines[0],
                "agent": "securite",
                "severite": severity_mapping.get(
                    extra.get("severity"),
                    "faible"
                ),
                "message": extra["message"],
                "suggestion": extra.get("fix") or (
                    f"Consulter la regle Semgrep : "
                    f"{issue['check_id']}"
                ),
                "detecte_par": ["semgrep"]
            })

    return remarks
