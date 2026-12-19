# Exemple volontairement fautif pour tester la revue automatique Reviewly.
# Je ne dois jamais merger ce fichier : il sert uniquement de declencheur.

import requests

API_KEY = "exemple-secret-en-dur"


def recuperer_utilisateurs(ids):
    resultats = []
    for identifiant in ids:
        for page in range(5):
            reponse = requests.get(
                f"https://api.example.com/users/{identifiant}?page={page}",
                headers={"Authorization": f"Bearer {API_KEY}"},
            )
            resultats.append(reponse.json())
    return resultats


def calculer(expression):
    try:
        return eval(expression)
    except:
        return None
