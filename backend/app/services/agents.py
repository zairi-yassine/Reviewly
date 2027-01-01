"""Les quatre agents de revue : Sécurité, Qualité, Performance, Tests.

Je garde les agents dans le backend, et pas dans le dossier orchestrator/,
parce que le Dockerfile du backend ne copie que backend/ : un agent placé
ailleurs existerait dans le dépôt mais pas dans le conteneur qui tourne.

Chaque agent n'a qu'un seul cerveau : le LLM OpenAI, avec la clé lue
uniquement depuis la variable d'environnement OPENAI_API_KEY. Je n'ai
pas de moteur de règles de secours : sans clé, ou si l'appel échoue,
l'agent lève une erreur claire que l'orchestrateur collecte dans le
rapport, plutôt que d'inventer des remarques d'une autre nature.

Chaque agent rend des remarques dans le même format que Bandit et Semgrep
(fichier, ligne, agent, severite, message, suggestion, detecte_par), pour
que l'agrégation, la publication GitHub et l'interface n'aient qu'un seul
format à comprendre.
"""

import json
import os

import requests


SEVERITES = ("critique", "eleve", "moyen", "faible")
AGENTS = ("securite", "qualite", "performance", "tests")

# Je décris le rôle de chaque agent une seule fois : ce texte sert de
# consigne au LLM, et il documente aussi ce que chaque agent cherche.
ROLES = {
    "securite": (
        "les failles de sécurité : exécution de code arbitraire, secrets "
        "en dur, injections, désérialisation dangereuse, cryptographie faible"
    ),
    "qualite": (
        "la lisibilité et la robustesse : exceptions avalées, fonctions "
        "trop longues, valeurs par défaut mutables, code de débogage oublié"
    ),
    "performance": (
        "les lenteurs évitables : boucles imbriquées, concaténations de "
        "chaînes en boucle, appels réseau sans timeout"
    ),
    "tests": (
        "les fonctions publiques sans test et les cas de test manquants "
        "(cas nominal, cas limite, cas d'erreur)"
    ),
}


class ErreurAgent(Exception):
    """Erreur d'agent destinée à être lue telle quelle dans le rapport.

    Je distingue ces erreurs des bugs de programmation : leur message est
    rédigé pour l'utilisateur (clé manquante, réseau, quota), et
    l'orchestrateur le copie dans le rapport sans le reformuler.
    """


def _remarque(fichier, ligne, agent, severite, message, suggestion):
    return {
        "fichier": fichier,
        "ligne": ligne,
        "agent": agent,
        "severite": severite,
        "message": message,
        "suggestion": suggestion,
        # Je mets la provenance dans detecte_par, comme Bandit et Semgrep :
        # l'interface peut ainsi dire quel agent LLM a produit la remarque,
        # sans changer le format des remarques.
        "detecte_par": [f"agent-{agent}-llm"],
    }


# ---------------------------------------------------------------------------
# Point d'entrée d'un agent
# ---------------------------------------------------------------------------

def run_agent(agent, files):
    """Lance un agent LLM sur les fichiers et rend ses remarques.

    Je lève une ErreurAgent explicite si la clé manque ou si l'appel
    échoue : l'orchestrateur isole chaque agent, donc cette erreur
    n'empêche pas les trois autres de rendre leurs remarques, et elle
    apparaît dans le rapport au lieu d'un silence trompeur.
    """
    if not files:
        return {"agent": agent, "remarques": []}

    # Je lis la clé uniquement depuis l'environnement : elle vit dans le
    # .env local de chacun et ne doit jamais entrer dans le dépôt.
    cle = os.getenv("OPENAI_API_KEY", "").strip()
    if not cle:
        raise ErreurAgent(
            "OPENAI_API_KEY manquante : je ne peux pas lancer l'agent "
            "sans clé OpenAI (à mettre dans le fichier .env local)."
        )

    remarques = _remarques_llm(agent, files, cle)
    return {"agent": agent, "remarques": remarques}


# ---------------------------------------------------------------------------
# Appel LLM (OpenAI, réponse JSON stricte)
# ---------------------------------------------------------------------------

def _remarques_llm(agent, files, cle):
    # Je borne le code envoyé : au-delà, le coût et le temps de réponse
    # explosent pour un bénéfice faible sur une revue de PR.
    morceaux = []
    for fichier in files:
        contenu = fichier["content"][:6000]
        # Je numérote chaque ligne avant l'envoi : sans numéros, le modèle
        # doit compter lui-même et se décale, surtout avec les lignes
        # vides et les commentaires en tête de fichier. Là, il copie le
        # numéro affiché, et le commentaire tombe sur la bonne ligne.
        lignes_numerotees = "\n".join(
            f"{numero} | {ligne}"
            for numero, ligne in enumerate(contenu.splitlines(), start=1)
        )
        morceaux.append(f"### {fichier['filename']}\n{lignes_numerotees}")
    code = "\n\n".join(morceaux)

    consigne = (
        f"Tu es l'agent {agent} d'une plateforme de revue de code. "
        f"Tu cherches uniquement {ROLES[agent]}. "
        "Réponds uniquement avec un objet JSON de la forme "
        '{"remarques": [{"fichier": "...", "ligne": 1, '
        '"severite": "critique|eleve|moyen|faible", '
        '"message": "...", "suggestion": "..."}]}. '
        "Chaque ligne du code est préfixée par son numéro suivi de | : "
        "utilise ce numéro affiché comme valeur de ligne, sans compter "
        "toi-même. La ligne doit exister dans le fichier cité. "
        "Message et suggestion en français, courts et concrets. "
        "Si tu ne trouves rien, renvoie une liste vide."
    )

    try:
        reponse = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {cle}"},
            json={
                "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": consigne},
                    {"role": "user", "content": code},
                ],
            },
            # Je mets un timeout court parce que quatre agents tournent en
            # parallèle : un agent lent ne doit pas bloquer toute la revue.
            timeout=20,
        )
        reponse.raise_for_status()
    except requests.Timeout:
        raise ErreurAgent(
            "Appel OpenAI trop lent (timeout de 20 secondes)."
        ) from None
    except requests.HTTPError as erreur:
        # Je donne le code HTTP parce qu'il distingue les causes : 401 pour
        # une clé refusée, 429 pour un quota épuisé, 5xx côté OpenAI.
        statut = erreur.response.status_code if erreur.response is not None else "?"
        raise ErreurAgent(
            f"Appel OpenAI refusé (HTTP {statut}) : vérifie la clé et le quota."
        ) from None
    except requests.RequestException:
        raise ErreurAgent(
            "Appel OpenAI impossible : problème de réseau."
        ) from None

    try:
        contenu = reponse.json()["choices"][0]["message"]["content"]
        brut = json.loads(contenu)
    except (ValueError, KeyError, IndexError, TypeError):
        raise ErreurAgent(
            "Réponse OpenAI illisible : je n'ai pas reçu le JSON attendu."
        ) from None

    return _valider_remarques_llm(brut, agent, files)


def _valider_remarques_llm(brut, agent, files):
    """Je ne fais pas confiance à la réponse du modèle.

    Un LLM peut inventer un fichier, une ligne hors bornes ou une
    sévérité inconnue ; publier cela sur une PR casserait la confiance
    dans l'outil. Je rejette donc chaque remarque invalide, et je lève
    une erreur si la structure globale est fausse.
    """
    if not isinstance(brut, dict) or not isinstance(brut.get("remarques"), list):
        raise ErreurAgent(
            "Réponse OpenAI illisible : pas de liste de remarques."
        )

    lignes_par_fichier = {
        fichier["filename"]: len(fichier["content"].splitlines())
        for fichier in files
    }

    remarques = []
    for item in brut["remarques"]:
        if not isinstance(item, dict):
            continue
        fichier = item.get("fichier")
        ligne = item.get("ligne")
        severite = item.get("severite")
        message = item.get("message")
        suggestion = item.get("suggestion")

        if fichier not in lignes_par_fichier:
            continue
        if type(ligne) is not int or not 1 <= ligne <= lignes_par_fichier[fichier]:
            continue
        if severite not in SEVERITES:
            continue
        if not isinstance(message, str) or not message.strip():
            continue
        if not isinstance(suggestion, str) or not suggestion.strip():
            continue

        remarques.append(_remarque(
            fichier,
            ligne,
            agent,
            severite,
            message.strip()[:500],
            suggestion.strip()[:1000],
        ))

    return remarques
