"""Les quatre agents de revue : Sécurité, Qualité, Performance, Tests.

Je garde les agents dans le backend, et pas dans le dossier orchestrator/,
parce que le Dockerfile du backend ne copie que backend/ : un agent placé
ailleurs existerait dans le dépôt mais pas dans le conteneur qui tourne.

Chaque agent rend des remarques dans le même format que Bandit et Semgrep
(fichier, ligne, agent, severite, message, suggestion, detecte_par), pour
que l'agrégation, la publication GitHub et l'interface n'aient qu'un seul
format à comprendre.
"""

import ast
import json
import os
import re

import requests


SEVERITES = ("critique", "eleve", "moyen", "faible")
AGENTS = ("securite", "qualite", "performance", "tests")

# Je décris le rôle de chaque agent une seule fois : ce texte sert de
# consigne au LLM, et il documente aussi ce que le repli par règles cherche.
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


def _remarque(fichier, ligne, agent, severite, message, suggestion, source):
    return {
        "fichier": fichier,
        "ligne": ligne,
        "agent": agent,
        "severite": severite,
        "message": message,
        "suggestion": suggestion,
        # Je mets la provenance dans detecte_par, comme Bandit et Semgrep :
        # l'interface peut ainsi dire honnêtement si une remarque vient du
        # LLM ou du repli par règles, sans changer le format des remarques.
        "detecte_par": [source],
    }


def _source(agent, mode):
    return f"agent-{agent}-{'llm' if mode == 'llm' else 'regles'}"


# ---------------------------------------------------------------------------
# Point d'entrée d'un agent
# ---------------------------------------------------------------------------

def run_agent(agent, files):
    """Lance un agent sur les fichiers et rend ses remarques et son mode.

    Je tente d'abord le LLM si une clé est présente. Au moindre problème
    (pas de clé, timeout, réponse illisible), je retombe sur les règles
    locales : une démo ou une revue ne doit jamais échouer parce qu'une
    clé manque ou qu'un service externe est lent. Le champ "mode" dit
    lequel des deux a réellement produit les remarques.
    """
    if not files:
        return {"agent": agent, "mode": "repli", "remarques": []}

    cle = os.getenv("OPENAI_API_KEY", "").strip()
    if cle:
        try:
            remarques = _remarques_llm(agent, files, cle)
            return {"agent": agent, "mode": "llm", "remarques": remarques}
        except Exception:
            # Je ne laisse pas l'erreur remonter ici : le repli ci-dessous
            # produit quand même une revue, et le mode "repli" la signale.
            pass

    remarques = _remarques_regles(agent, files)
    return {"agent": agent, "mode": "repli", "remarques": remarques}


# ---------------------------------------------------------------------------
# Chemin LLM (OpenAI, réponse JSON stricte)
# ---------------------------------------------------------------------------

def _remarques_llm(agent, files, cle):
    # Je borne le code envoyé : au-delà, le coût et le temps de réponse
    # explosent pour un bénéfice faible sur une revue de PR.
    morceaux = []
    for fichier in files:
        contenu = fichier["content"][:6000]
        morceaux.append(f"### {fichier['filename']}\n{contenu}")
    code = "\n\n".join(morceaux)

    consigne = (
        f"Tu es l'agent {agent} d'une plateforme de revue de code. "
        f"Tu cherches uniquement {ROLES[agent]}. "
        "Réponds uniquement avec un objet JSON de la forme "
        '{"remarques": [{"fichier": "...", "ligne": 1, '
        '"severite": "critique|eleve|moyen|faible", '
        '"message": "...", "suggestion": "..."}]}. '
        "La ligne doit exister dans le fichier cité. "
        "Message et suggestion en français, courts et concrets. "
        "Si tu ne trouves rien, renvoie une liste vide."
    )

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

    contenu = reponse.json()["choices"][0]["message"]["content"]
    brut = json.loads(contenu)
    return _valider_remarques_llm(brut, agent, files)


def _valider_remarques_llm(brut, agent, files):
    """Je ne fais pas confiance à la réponse du modèle.

    Un LLM peut inventer un fichier, une ligne hors bornes ou une
    sévérité inconnue ; publier cela sur une PR casserait la confiance
    dans l'outil. Je rejette donc chaque remarque invalide, et je lève
    une erreur si la structure globale est fausse, ce qui déclenche le
    repli par règles dans run_agent.
    """
    if not isinstance(brut, dict) or not isinstance(brut.get("remarques"), list):
        raise ValueError("Réponse LLM sans liste de remarques")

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
            _source(agent, "llm"),
        ))

    return remarques


# ---------------------------------------------------------------------------
# Repli déterministe par règles
#
# Je lis le code avec le module ast plutôt qu'avec des expressions
# régulières partout : je sais alors si "eval" est un vrai appel ou juste
# un mot dans un commentaire, ce qui évite les faux positifs embarrassants
# pendant une démonstration.
# ---------------------------------------------------------------------------

def _remarques_regles(agent, files):
    fonctions = {
        "securite": _regles_securite,
        "qualite": _regles_qualite,
        "performance": _regles_performance,
        "tests": _regles_tests,
    }
    return fonctions[agent](files)


def _arbre(fichier):
    """Parse un fichier ; rend None si le code ne se parse pas."""
    try:
        return ast.parse(fichier["content"])
    except SyntaxError:
        return None


def _nom_appel(noeud):
    """Rend le nom simple d'un appel : eval, os.system, requests.get..."""
    fonction = noeud.func
    if isinstance(fonction, ast.Name):
        return fonction.id
    if isinstance(fonction, ast.Attribute):
        base = fonction.value
        if isinstance(base, ast.Name):
            return f"{base.id}.{fonction.attr}"
        return fonction.attr
    return ""


def _regles_securite(files):
    remarques = []
    source = _source("securite", "repli")

    for fichier in files:
        nom = fichier["filename"]
        arbre = _arbre(fichier)
        if arbre is None:
            continue

        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.Call):
                appel = _nom_appel(noeud)

                if appel in ("eval", "exec"):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "critique",
                        f"Utilisation de {appel}() : le code reçu est exécuté tel quel.",
                        "Remplacer par une analyse explicite des données "
                        "(par exemple ast.literal_eval pour des littéraux).",
                        source,
                    ))
                elif appel in ("os.system", "os.popen"):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "eleve",
                        f"Utilisation de {appel}() : risque d'injection de commande.",
                        "Utiliser subprocess.run avec une liste d'arguments, sans shell.",
                        source,
                    ))
                elif appel.startswith("subprocess.") and any(
                    mot.arg == "shell"
                    and isinstance(mot.value, ast.Constant)
                    and mot.value.value is True
                    for mot in noeud.keywords
                ):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "eleve",
                        "subprocess avec shell=True : risque d'injection de commande.",
                        "Passer la commande en liste d'arguments et retirer shell=True.",
                        source,
                    ))
                elif appel in ("pickle.load", "pickle.loads"):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "eleve",
                        "Désérialisation pickle : un fichier piégé peut exécuter du code.",
                        "Utiliser un format de données sûr comme JSON.",
                        source,
                    ))
                elif appel in ("hashlib.md5", "hashlib.sha1"):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "moyen",
                        f"Utilisation de {appel}() : algorithme de hachage faible.",
                        "Utiliser hashlib.sha256 pour l'intégrité, et bcrypt "
                        "ou argon2 pour les mots de passe.",
                        source,
                    ))
                elif appel == "yaml.load" and not any(
                    mot.arg == "Loader" for mot in noeud.keywords
                ):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "eleve",
                        "yaml.load sans Loader explicite peut construire des objets arbitraires.",
                        "Utiliser yaml.safe_load.",
                        source,
                    ))
                elif appel.endswith(".execute") and noeud.args and isinstance(
                    noeud.args[0], (ast.JoinedStr, ast.BinOp)
                ):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "eleve",
                        "Requête SQL construite par concaténation : risque d'injection SQL.",
                        "Utiliser une requête paramétrée avec des placeholders.",
                        source,
                    ))

            if isinstance(noeud, ast.Assign):
                for cible in noeud.targets:
                    if not isinstance(cible, ast.Name):
                        continue
                    if not re.search(
                        r"(password|passwd|secret|token|api_?key)",
                        cible.id,
                        re.IGNORECASE,
                    ):
                        continue
                    valeur = noeud.value
                    if not (
                        isinstance(valeur, ast.Constant)
                        and isinstance(valeur.value, str)
                        and len(valeur.value) >= 6
                    ):
                        continue
                    # Je laisse passer les valeurs d'exemple évidentes,
                    # sinon chaque .env.example déclencherait une alerte.
                    if re.search(
                        r"(your_|example|changeme|placeholder|xxx)",
                        valeur.value,
                        re.IGNORECASE,
                    ):
                        continue
                    remarques.append(_remarque(
                        nom, noeud.lineno, "securite", "eleve",
                        f"Secret en dur dans la variable {cible.id}.",
                        "Lire le secret depuis une variable d'environnement "
                        "et le retirer de l'historique Git s'il y a été commité.",
                        source,
                    ))

    return remarques


def _regles_qualite(files):
    remarques = []
    source = _source("qualite", "repli")

    for fichier in files:
        nom = fichier["filename"]
        arbre = _arbre(fichier)

        if arbre is None:
            # Je signale le fichier illisible ici plutôt que de le passer
            # sous silence : les autres agents l'ignorent, quelqu'un doit
            # dire pourquoi il n'a pas été revu.
            remarques.append(_remarque(
                nom, 1, "qualite", "eleve",
                "Le fichier ne se parse pas : erreur de syntaxe Python.",
                "Corriger la syntaxe puis relancer l'analyse.",
                source,
            ))
            continue

        for numero, ligne in enumerate(fichier["content"].splitlines(), 1):
            if re.search(r"#.*\b(TODO|FIXME)\b", ligne):
                remarques.append(_remarque(
                    nom, numero, "qualite", "faible",
                    "Commentaire TODO/FIXME laissé dans le code.",
                    "Transformer ce point en issue suivie ou le traiter avant la fusion.",
                    source,
                ))

        for noeud in ast.walk(arbre):
            if isinstance(noeud, ast.ExceptHandler):
                if noeud.type is None:
                    remarques.append(_remarque(
                        nom, noeud.lineno, "qualite", "moyen",
                        "except nu : toutes les erreurs sont avalées, y compris les bugs.",
                        "Capturer l'exception précise attendue et journaliser le reste.",
                        source,
                    ))
                elif len(noeud.body) == 1 and isinstance(noeud.body[0], ast.Pass):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "qualite", "moyen",
                        "Exception capturée puis ignorée en silence.",
                        "Journaliser l'erreur ou la laisser remonter si elle est inattendue.",
                        source,
                    ))

            elif isinstance(noeud, ast.Call) and _nom_appel(noeud) == "print":
                remarques.append(_remarque(
                    nom, noeud.lineno, "qualite", "faible",
                    "print() de débogage dans le code applicatif.",
                    "Utiliser le module logging, configurable par niveau.",
                    source,
                ))

            elif isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                longueur = (noeud.end_lineno or noeud.lineno) - noeud.lineno + 1
                if longueur > 50:
                    remarques.append(_remarque(
                        nom, noeud.lineno, "qualite", "moyen",
                        f"La fonction {noeud.name} fait {longueur} lignes : "
                        "elle fait probablement plusieurs choses.",
                        "Extraire les étapes en fonctions nommées, testables séparément.",
                        source,
                    ))
                for defaut in noeud.args.defaults:
                    if isinstance(defaut, (ast.List, ast.Dict, ast.Set)):
                        remarques.append(_remarque(
                            nom, noeud.lineno, "qualite", "moyen",
                            f"Valeur par défaut mutable dans {noeud.name} : "
                            "elle est partagée entre tous les appels.",
                            "Mettre None par défaut et créer l'objet dans la fonction.",
                            source,
                        ))

    return remarques


def _regles_performance(files):
    remarques = []
    source = _source("performance", "repli")

    for fichier in files:
        nom = fichier["filename"]
        arbre = _arbre(fichier)
        if arbre is None:
            continue

        # Je descends l'arbre en comptant la profondeur de boucle, parce
        # qu'ast.walk perd l'information "je suis déjà dans une boucle".
        def visiter(noeud, profondeur_boucle):
            if isinstance(noeud, (ast.For, ast.While)):
                if profondeur_boucle >= 1:
                    remarques.append(_remarque(
                        nom, noeud.lineno, "performance", "moyen",
                        "Boucle imbriquée : le coût grandit avec le produit des tailles.",
                        "Vérifier si un dictionnaire, un ensemble ou un "
                        "regroupement préalable évite la boucle interne.",
                        source,
                    ))
                profondeur_boucle += 1

            if profondeur_boucle >= 1 and isinstance(noeud, ast.AugAssign):
                if isinstance(noeud.op, ast.Add) and isinstance(
                    noeud.value, (ast.Constant, ast.JoinedStr)
                ) and isinstance(
                    getattr(noeud.value, "value", None), (str, type(None))
                ):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "performance", "faible",
                        "Concaténation de chaînes en boucle : chaque tour recopie la chaîne.",
                        "Accumuler dans une liste puis joindre avec ''.join(...).",
                        source,
                    ))

            if isinstance(noeud, ast.Call):
                appel = _nom_appel(noeud)
                if appel.startswith("requests.") and appel.split(".")[-1] in (
                    "get", "post", "put", "patch", "delete", "head", "request",
                ) and not any(mot.arg == "timeout" for mot in noeud.keywords):
                    remarques.append(_remarque(
                        nom, noeud.lineno, "performance", "moyen",
                        f"Appel {appel} sans timeout : il peut bloquer indéfiniment.",
                        "Ajouter un timeout explicite, par exemple timeout=10.",
                        source,
                    ))
                if appel == "range" and noeud.args and isinstance(
                    noeud.args[0], ast.Call
                ) and _nom_appel(noeud.args[0]) == "len":
                    remarques.append(_remarque(
                        nom, noeud.lineno, "performance", "faible",
                        "range(len(...)) complique la lecture sans rien apporter.",
                        "Itérer directement, ou utiliser enumerate si l'indice sert.",
                        source,
                    ))

            for enfant in ast.iter_child_nodes(noeud):
                visiter(enfant, profondeur_boucle)

        visiter(arbre, 0)

    return remarques


def _regles_tests(files):
    remarques = []
    source = _source("tests", "repli")

    # Je cherche les tests dans les fichiers fournis : dans une PR, le
    # fichier de test modifié arrive avec le code, et c'est exactement le
    # moment où je peux dire si la nouvelle fonction est couverte.
    contenu_tests = "\n".join(
        fichier["content"]
        for fichier in files
        if "test" in fichier["filename"].lower()
    )

    for fichier in files:
        nom = fichier["filename"]
        if "test" in nom.lower():
            continue
        arbre = _arbre(fichier)
        if arbre is None:
            continue

        compte = 0
        for noeud in arbre.body:
            if not isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if noeud.name.startswith("_") or noeud.name == "main":
                continue
            if f"test_{noeud.name}" in contenu_tests:
                continue
            # Je plafonne par fichier : vingt remarques identiques noient
            # les autres agents et donnent envie de tout ignorer.
            if compte >= 5:
                break
            compte += 1
            remarques.append(_remarque(
                nom, noeud.lineno, "tests", "faible",
                f"La fonction publique {noeud.name} n'a pas de test correspondant.",
                f"Ajouter test_{noeud.name} couvrant le cas nominal et un "
                "cas limite (entrée vide ou invalide).",
                source,
            ))

    return remarques
