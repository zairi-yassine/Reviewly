"""Agrégation et déduplication des remarques.

Bandit, Semgrep et les quatre agents peuvent signaler le même problème :
sans cette étape, la PR recevrait quatre fois le même commentaire et
l'équipe cesserait de lire les revues. Je fusionne donc les remarques
qui parlent du même endroit avec le même message, en gardant la
sévérité la plus haute et la liste complète des sources.
"""

import re
import unicodedata


# Je donne un rang numérique aux sévérités pour comparer et trier sans
# dépendre de l'ordre alphabétique, qui mettrait "critique" avant
# "eleve" par hasard mais "faible" avant "moyen" à tort.
RANG_SEVERITE = {
    "critique": 4,
    "eleve": 3,
    "moyen": 2,
    "faible": 1,
}


def _message_normalise(message):
    # Je retire accents, casse et ponctuation parce que deux outils
    # écrivent rarement le même message au caractère près, alors qu'ils
    # parlent bien du même problème.
    texte = unicodedata.normalize("NFKD", message or "")
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = re.sub(r"[^a-z0-9]+", " ", texte.lower())
    return texte.strip()


def aggregate_remarks(remarks):
    """Fusionne les doublons et trie par sévérité décroissante."""
    fusionnees = {}

    for remarque in remarks:
        cle = (
            remarque["fichier"],
            remarque["ligne"],
            _message_normalise(remarque["message"]),
        )

        if cle not in fusionnees:
            copie = dict(remarque)
            copie["detecte_par"] = list(remarque.get("detecte_par", []))
            fusionnees[cle] = copie
            continue

        existante = fusionnees[cle]

        # Je garde la sévérité la plus haute, et la suggestion qui va
        # avec : c'est elle qui décrit le risque le plus sérieux.
        if RANG_SEVERITE.get(remarque["severite"], 0) > RANG_SEVERITE.get(
            existante["severite"], 0
        ):
            existante["severite"] = remarque["severite"]
            existante["suggestion"] = remarque["suggestion"]
            existante["agent"] = remarque["agent"]

        for source in remarque.get("detecte_par", []):
            if source not in existante["detecte_par"]:
                existante["detecte_par"].append(source)

    resultat = list(fusionnees.values())
    # Je trie par sévérité d'abord : sur une PR comme dans l'interface,
    # ce qui peut casser la production doit se lire en premier.
    resultat.sort(key=lambda r: (
        -RANG_SEVERITE.get(r["severite"], 0),
        r["fichier"],
        r["ligne"],
    ))
    return resultat
