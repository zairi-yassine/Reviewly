
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import hmac
import hashlib
import os
import time
import json
import re

from dotenv import load_dotenv
from urllib.parse import urlparse, parse_qs

from app.services.integration import REVIEWLY_MODE, prepare_final_remarks
from app.services.aggregation import aggregate_remarks
from app.services.orchestrator import run_agents
from app.services.reports import (
    build_report,
    get_latest_report,
    save_report,
)

from app.services.github_client import get_pr_code
from app.services.static_analysis import run_static_analysis
from app.services.comments import (
    get_pr_head_sha,
    is_commit_current
)
from app.services.publisher import publish_remarks
from app.services.sanitizer import sanitize_remarks


load_dotenv()

app = FastAPI(title="Reviewly API")

# Je limite le CORS à l'interface locale : l'API n'a pas vocation à être
# appelée depuis n'importe quel site, et la démo tourne sur le port 3000.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")

ALLOWED_REPOS = {
    repo.strip().lower()
    for repo in os.getenv(
        "GITHUB_ALLOWED_REPOS", ""
    ).split(",")
    if repo.strip()
}


# ---------- Santé, démo et rapport ----------
#
# Je prévois une démo sans GitHub ni ngrok parce que le jour de la
# présentation, le tunnel ou le token peuvent tomber : coller du code
# dans l'interface doit suffire à montrer les quatre agents en action.

class DemoRequest(BaseModel):
    filename: str
    code: str


@app.get("/health")
def health():
    # Je dis si la clé est présente (jamais sa valeur) : c'est la première
    # chose à vérifier quand les agents ne rendent aucune remarque.
    return {
        "status": "ok",
        "mode": REVIEWLY_MODE,
        "agents": "llm",
        "cle_openai_presente": bool(
            os.getenv("OPENAI_API_KEY", "").strip()
        ),
    }


@app.post("/demo/analyze")
def demo_analyze(demande: DemoRequest):
    nom = os.path.basename(demande.filename.strip())
    if not nom.endswith(".py"):
        raise HTTPException(
            status_code=400,
            detail="Le nom de fichier doit se terminer par .py",
        )
    if not demande.code.strip():
        raise HTTPException(
            status_code=400,
            detail="Le code à analyser est vide",
        )
    # Je borne la taille pour qu'un collage énorme ne bloque pas les
    # agents ni le navigateur pendant la démonstration.
    if len(demande.code) > 50000:
        raise HTTPException(
            status_code=400,
            detail="Code trop long (50 000 caractères maximum)",
        )

    fichiers = [{"filename": nom, "content": demande.code}]
    resultat = run_agents(fichiers)
    remarques = sanitize_remarks(
        aggregate_remarks(resultat["remarques"])
    )

    rapport = build_report(
        source="demo",
        contexte={"fichier": nom},
        mode=resultat["mode"],
        erreurs=resultat["erreurs"],
        remarques=remarques,
    )
    save_report(rapport)
    return rapport


@app.get("/reports/latest")
def latest_report():
    rapport = get_latest_report()
    if rapport is None:
        raise HTTPException(
            status_code=404,
            detail="Aucun rapport pour le moment",
        )
    return rapport


# ---------- Traitement de la Pull Request ----------

def process_pull_request(owner, repo, pr_number, event_sha):

    start_time = time.perf_counter()

    try:
        # 1. Recuperation GitHub
        github_start = time.perf_counter()

        commit_sha = get_pr_head_sha(
            owner, repo, pr_number
        )

        # Verification du SHA recu dans le webhook
        if commit_sha != event_sha:
            print("[Analyse] Webhook obsolete ignore")
            return

        print(f"[GitHub] PR #{pr_number}")
        print(f"[GitHub] Commit : {commit_sha}")

        files = get_pr_code(
            owner, repo, pr_number
        )

        print(
            f"[GitHub] {len(files)} "
            "fichier(s) Python recupere(s)"
        )

        github_duration = (
            time.perf_counter() - github_start
        )

        print(
            f"[Performance] GitHub : "
            f"{github_duration:.2f} s"
        )

        if not files:
            print("[Analyse] Aucun fichier Python")
            return

        # 2. Verification de la version
        for file in files:

            params = parse_qs(
                urlparse(file["contents_url"]).query
            )

            file_sha = params.get("ref", [None])[0]

            if file_sha != commit_sha:
                print("[Analyse] Version incoherente")
                return

        if not is_commit_current(
            owner, repo, pr_number, commit_sha
        ):
            print("[Analyse] Commit modifie")
            return

        # 3. Analyse statique
        analysis_start = time.perf_counter()

        print("[Analyse] Demarrage")

        static_result = run_static_analysis(files)

        remarks = sanitize_remarks(
            static_result["remarques"]
        )

        errors = static_result["erreurs"]

        analysis_duration = (
            time.perf_counter() - analysis_start
        )

        print(f"[Analyse] Remarques : {len(remarks)}")
        print(f"[Analyse] Erreurs : {len(errors)}")

        print(
            f"[Performance] Analyse statique : "
            f"{analysis_duration:.2f} s"
        )

        if errors:
            print("[Analyse] Analyse incomplete")
            return

      # 4. Preparation des remarques finales
        final_remarks = prepare_final_remarks(
            owner,
            repo,
            pr_number,
            commit_sha,
            files,
            remarks
        )

        # 4. Publication GitHub
        publication_start = time.perf_counter()

        print("[Publication] Demarrage")

        summary = publish_remarks(
              owner,
              repo,
              pr_number,
              commit_sha,
              final_remarks
        )

        publication_duration = (
            time.perf_counter() - publication_start
        )

        print(
            f"[Performance] Publication : "
            f"{publication_duration:.2f} s"
        )

        if summary["status"] == "outdated":

            print(
               f"[Reviewly] Traitement PR "
               f"#{pr_number} interrompu : commit obsolete"
    )

        elif summary["status"] == "completed_with_errors":

            print("[Reviewly] Publication avec erreurs")

        else:

            print(
               f"[Reviewly] Traitement PR "
               f"#{pr_number} termine"
    )



    except Exception as e:

        print(
            f"[ERREUR] PR #{pr_number} : "
            f"{type(e).__name__}"
        )

    finally:

        total_duration = (
            time.perf_counter() - start_time
        )

        print(
            f"[Performance] Temps total PR "
            f"#{pr_number} : {total_duration:.2f} s"
        )

        if total_duration <= 180:
            print(
                "[Performance] Temps inferieur "
                "ou egal a 180 s"
            )
        else:
            print(
                "[Performance] Temps superieur a 180 s"
            )


# ---------- Webhook GitHub ----------

@app.post("/webhook")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks
):

    # 1. Verification de la signature
    signature = request.headers.get(
        "X-Hub-Signature-256"
    )

    if not signature:
        raise HTTPException(
            status_code=400,
            detail="Signature manquante"
        )

    if not WEBHOOK_SECRET:
        raise HTTPException(
            status_code=500,
            detail="Webhook non configure"
        )

    body = await request.body()

    expected_signature = "sha256=" + hmac.new(
        WEBHOOK_SECRET.encode(),
        body,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(
        expected_signature.encode("ascii"),
        signature.encode("utf-8")
    ):
        raise HTTPException(
            status_code=403,
            detail="Signature invalide"
        )

    # 2. Validation du JSON
    try:
        payload = json.loads(body)

    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=400,
            detail="JSON invalide"
        )

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail="Payload invalide"
        )

    # 3. Verification de l'evenement
    event_type = request.headers.get(
        "X-GitHub-Event"
    )

    if event_type != "pull_request":
        return {"status": "success"}

    action = payload.get("action")

    if action not in [
        "opened",
        "synchronize",
        "reopened"
    ]:
        return {"status": "success"}

    # 4. Validation des informations de la PR
    try:
        pr_number = payload["number"]
        owner = payload["repository"]["owner"]["login"]
        repo = payload["repository"]["name"]
        event_sha = payload["pull_request"]["head"]["sha"]

    except (KeyError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Payload incomplet"
        )

    if (
        type(pr_number) is not int
        or pr_number <= 0
        or not isinstance(owner, str)
        or not owner.strip()
        or not isinstance(repo, str)
        or not repo.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="Informations PR invalides"
        )

    # Verification du SHA
    if (
        not isinstance(event_sha, str)
        or not re.fullmatch(
            r"[0-9a-fA-F]{40}", event_sha
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="SHA invalide"
        )

    event_sha = event_sha.lower()

    # 5. Verification du depot autorise
    full_name = f"{owner}/{repo}".lower()

    if full_name not in ALLOWED_REPOS:
        raise HTTPException(
            status_code=403,
            detail="Depot non autorise"
        )

    # 6. Lancement du traitement
    print(
        f"Evenement recu : PR #{pr_number} "
        f"- Action : {action}"
    )

    background_tasks.add_task(
        process_pull_request,
        owner,
        repo,
        pr_number,
        event_sha
    )

    return {
        "status": "accepted",
        "pull_request": pr_number
    }
