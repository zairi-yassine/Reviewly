
from app.services.bandit_analyzer import analyze_with_bandit
from app.services.semgrep_analyzer import analyze_with_semgrep


def run_static_analysis(files):

    remarks = []
    errors = []

    for file in files:

        filename = file["filename"]

        print(f"[Analyse] Fichier : {filename}")

        # 1. Analyse Bandit
        try:
            bandit_results = analyze_with_bandit(file)

            remarks.extend(bandit_results)

            print(
                f"[Bandit] {len(bandit_results)} remarque(s)"
            )

        except Exception as e:
            errors.append({
                "fichier": filename,
                "outil": "bandit",
                "erreur": type(e).__name__
            })

            print(f"[Bandit] Erreur : {type(e).__name__}")

        # 2. Analyse Semgrep
        try:
            semgrep_results = analyze_with_semgrep(file)

            remarks.extend(semgrep_results)

            print(
                f"[Semgrep] {len(semgrep_results)} remarque(s)"
            )

        except Exception as e:
            errors.append({
                "fichier": filename,
                "outil": "semgrep",
                "erreur": type(e).__name__
            })

            print(f"[Semgrep] Erreur : {type(e).__name__}")

    # 3. Trier les remarques
    remarks.sort(
        key=lambda item: (item["fichier"], item["ligne"])
    )

    print(f"[Analyse] Total : {len(remarks)} remarque(s)")

    return {
        "remarques": remarks,
        "erreurs": errors
    }
