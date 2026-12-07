# Reviewly — Documentation technique du Lot 2

## Intégration GitHub, analyse statique et publication des commentaires

**Responsable :** Maryem Mafrouz
**Projet :** Plateforme de revue de code assistée par agents LLM
**Branche cible :** `lot2-github-integration`

---

## 1. Présentation

Reviewly est une plateforme intelligente de revue automatique de code source basée sur l'analyse statique et les agents LLM.

Le Lot 2 assure l'intégration entre GitHub et la plateforme. Il permet de détecter les événements liés aux Pull Requests, de récupérer les fichiers Python modifiés, d'analyser leur code source et de publier les remarques directement sur GitHub.

## 2. Objectifs du Lot 2

- Recevoir automatiquement les événements GitHub via un webhook.
- Vérifier l'authenticité des requêtes reçues.
- Contrôler les dépôts autorisés.
- Récupérer les fichiers Python et leurs modifications.
- Identifier les lignes ajoutées ou modifiées.
- Détecter les vulnérabilités avec Bandit et Semgrep.
- Normaliser les résultats dans un format JSON commun.
- Publier des commentaires directement sur les lignes concernées.
- Éviter les publications répétées pour un même commit.
- Protéger les informations sensibles.
- Préparer l'intégration avec les Lots 1 et 3.

## 3. Technologies utilisées

| Technologie | Utilisation |
|---|---|
| Python 3.11 | Développement du backend |
| FastAPI | API REST et réception des webhooks |
| Uvicorn | Serveur ASGI |
| GitHub REST API | Récupération du code et publication |
| Requests | Communication HTTP |
| Bandit | Analyse de sécurité Python |
| Semgrep | Analyse statique basée sur des règles |
| Docker | Conteneurisation |
| Docker Compose | Gestion des services |
| Ngrok | Exposition publique du webhook local |
| PostgreSQL | Base de données prévue pour le Lot 3 |
| Pytest | Tests unitaires |
| HTTPX | Tests de l'API FastAPI |
| HMAC-SHA256 | Vérification des signatures GitHub |

## 4. Architecture fonctionnelle

Le fonctionnement du Lot 2 suit les étapes suivantes :

1. Création ou modification d'une Pull Request sur GitHub.
2. Envoi d'un événement au webhook FastAPI via Ngrok.
3. Vérification de la signature HMAC-SHA256.
4. Validation du dépôt, du numéro de PR et du SHA.
5. Récupération des fichiers Python via GitHub REST API.
6. Vérification de la cohérence des diffs.
7. Analyse statique avec Bandit et Semgrep.
8. Filtrage des résultats selon les lignes modifiées.
9. Normalisation et protection des remarques.
10. Préparation des remarques finales.
11. Publication des commentaires sur GitHub.
12. Génération d'un résumé de publication.

## 5. Structure des fichiers

| Fichier | Responsabilité |
|---|---|
| `backend/app/main.py` | Webhook et coordination du traitement |
| `github_client.py` | Communication avec GitHub REST API |
| `diff_parser.py` | Extraction des lignes ajoutées et validation des diffs |
| `bandit_analyzer.py` | Analyse de sécurité avec Bandit |
| `semgrep_analyzer.py` | Analyse statique avec Semgrep |
| `static_analysis.py` | Coordination des deux analyseurs |
| `sanitizer.py` | Masquage des informations sensibles |
| `comments.py` | Publication et prévention des doublons |
| `publisher.py` | Publication multiple et résumé |
| `integration.py` | Préparation de l'intégration des trois lots |
| `backend/tests/` | Tests unitaires |
| `backend/test_concurrent_comments.py` | Test de publication concurrente |
| `backend/Dockerfile` | Construction de l'image backend |
| `backend/.dockerignore` | Exclusion des fichiers inutiles et sensibles |
| `docker-compose.yml` | Configuration des services |
| `.env.example` | Exemple de configuration |
| `.gitignore` | Protection des fichiers locaux |

Les modules Python spécialisés sont situés dans `backend/app/services/`.

## 6. Installation et configuration

### 6.1. Prérequis

- Git
- Docker Desktop
- Docker Compose
- Un compte GitHub
- Un compte Ngrok
- Un dépôt GitHub de test

### 6.2. Variables d'environnement

Copier le fichier `.env.example` :

```powershell
Copy-Item .env.example .env
```

Configurer les variables suivantes :

| Variable | Description |
|---|---|
| `GITHUB_TOKEN` | Jeton d'accès à GitHub |
| `GITHUB_WEBHOOK_SECRET` | Secret de vérification du webhook |
| `GITHUB_ALLOWED_REPOS` | Liste des dépôts autorisés |
| `NGROK_AUTHTOKEN` | Jeton d'authentification Ngrok |
| `REVIEWLY_MODE` | Mode de fonctionnement |
| `DATABASE_URL` | Connexion PostgreSQL |
| `OPENAI_API_KEY` | Clé prévue pour les agents LLM |

Les véritables clés ne doivent jamais être publiées sur GitHub.

### 6.3. Démarrage

Depuis la racine du projet :

```powershell
docker compose up -d --build
```

Vérifier les conteneurs :

```powershell
docker compose ps
```

Consulter les logs :

```powershell
docker compose logs -f backend
```

### 6.4. Services disponibles

| Service | Adresse locale |
|---|---|
| FastAPI | http://localhost:8000 |
| Swagger | http://localhost:8000/docs |
| Inspecteur Ngrok | http://localhost:4040 |
| PostgreSQL | localhost:5433 |

Pour arrêter les services :

```powershell
docker compose stop
```

## 7. Configuration GitHub

### 7.1. Personal Access Token

Créer un Fine-grained Personal Access Token limité au dépôt de test.

Permissions nécessaires :

- Contents : Read-only.
- Pull requests : Read and write.
- Metadata : Read-only.

Enregistrer le jeton dans `GITHUB_TOKEN`.

### 7.2. Configuration du webhook

Dans le dépôt GitHub :

Settings → Webhooks → Add webhook.

Configurer :

- Payload URL : URL HTTPS Ngrok suivie de `/webhook`.
- Content type : `application/json`.
- Secret : même valeur que `GITHUB_WEBHOOK_SECRET`.
- SSL verification : activée.
- Events : Pull requests.
- Active : activé.

### 7.3. Événements pris en charge

| Action | Traitement |
|---|---|
| `opened` | Analyse d'une nouvelle PR |
| `synchronize` | Nouvelle analyse après modification |
| `reopened` | Analyse d'une PR réouverte |
| `closed` | Événement ignoré |
| `ping` | Confirmation de réception |

## 8. Analyse statique

### 8.1. Bandit

Bandit détecte les problèmes de sécurité dans le code Python, notamment :

- Mots de passe écrits en dur.
- Algorithmes de hachage faibles.
- Commandes système potentiellement dangereuses.
- Exceptions ignorées.

### 8.2. Semgrep

Semgrep analyse le code à partir de règles prédéfinies.

La configuration utilisée est `p/python`.

Les métriques sont désactivées et l'analyse utilise un seul processus de travail afin de limiter la consommation de ressources.

### 8.3. Filtrage des lignes

Le diff GitHub permet d'identifier les lignes ajoutées ou modifiées dans la nouvelle version du fichier.

Les problèmes détectés uniquement sur des lignes inchangées ne sont pas publiés.

Les fichiers supprimés et les fichiers non Python sont ignorés.

### 8.4. Validation des diffs

Le nombre d'ajouts et de suppressions présents dans le patch est comparé aux statistiques fournies par GitHub.

Lorsqu'un diff est absent ou incohérent, le traitement est interrompu afin d'éviter une analyse trompeuse.

## 9. Format commun des remarques

Chaque remarque est normalisée selon le contrat JSON du projet.

```json
{
    "fichier": "app.py",
    "ligne": 10,
    "agent": "securite",
    "severite": "eleve",
    "message": "Utilisation d'un algorithme de hachage faible",
    "suggestion": "Utiliser Argon2id ou bcrypt pour les mots de passe",
    "detecte_par": ["bandit"]
}
```

### Niveaux de sévérité

- `critique`
- `eleve`
- `moyen`
- `faible`

### Catégories d'agents prévues

- `securite`
- `qualite`
- `performance`
- `tests`

Les analyseurs statiques actuels produisent des remarques classées dans la catégorie `securite`.

## 10. Publication des commentaires

Les remarques sont publiées directement sur les lignes concernées de la Pull Request.

Chaque commentaire contient :

- La catégorie de la remarque.
- Le niveau de sévérité.
- La description du problème.
- Une suggestion de correction.
- Les outils ayant détecté le problème.

### 10.1. Prévention des doublons

Une empreinte SHA-256 est calculée à partir du commit et des caractéristiques de la remarque.

Cette empreinte est enregistrée dans un marqueur HTML invisible du commentaire GitHub.

Avant chaque publication, Reviewly vérifie si un commentaire possédant la même empreinte existe déjà.

Un verrou local protège également la publication contre les doublons liés aux traitements concurrents dans un même processus.

### 10.2. Vérification du commit

Reviewly compare le SHA reçu dans le webhook avec le SHA actuel de la Pull Request.

Des vérifications supplémentaires sont effectuées avant l'analyse et pendant la publication.

Si le commit devient obsolète, le traitement est interrompu.

### 10.3. Résumé de publication

Exemple :

```json
{
    "total": 6,
    "published": 2,
    "skipped": 1,
    "errors": 0,
    "unprocessed": 3,
    "status": "outdated"
}
```

Les statuts possibles sont :

| Statut | Signification |
|---|---|
| `completed` | Publication terminée sans erreur |
| `completed_with_errors` | Publication terminée avec des erreurs |
| `outdated` | Publication interrompue suite à un changement de commit |

## 11. Sécurité

Les mécanismes mis en place comprennent :

- Vérification HMAC-SHA256 des webhooks.
- Comparaison sécurisée des signatures.
- Validation du contenu JSON.
- Liste des dépôts autorisés.
- Validation du numéro de Pull Request.
- Validation du SHA du commit.
- Utilisation de jetons GitHub à permissions limitées.
- Masquage des secrets détectés dans les remarques.
- Protection des variables d'environnement.
- Exclusion des fichiers sensibles du contexte Docker.
- Prévention des doublons de publication.
- Gestion des erreurs et des délais d'exécution des analyseurs.

Le fichier `.env` est ignoré par Git.

Le fichier `.env.example` contient uniquement des valeurs d'exemple.

## 12. Intégration avec les autres lots

### 12.1. Répartition des responsabilités

| Lot | Responsable | Responsabilité |
|---|---|---|
| Lot 1 | Yassine Zairi | Agents LLM et orchestration LangGraph |
| Lot 2 | Maryem Mafrouz | Intégration GitHub et analyse statique |
| Lot 3 | Saad Abouelfath | Agrégation, stockage et dashboard |

### 12.2. Mode standalone

```env
REVIEWLY_MODE=standalone
```

Ce mode permet de tester indépendamment le Lot 2.

Les remarques issues de Bandit et Semgrep sont protégées puis publiées directement sur GitHub.

### 12.3. Mode integrated

```env
REVIEWLY_MODE=integrated
```

Ce mode est prévu pour le fonctionnement complet de Reviewly.

Le processus cible est :

1. Le Lot 2 récupère les fichiers et les diffs.
2. Le Lot 2 effectue l'analyse statique.
3. Le Lot 1 effectue l'analyse avec les agents LLM.
4. Le Lot 3 agrège et déduplique les remarques.
5. Le Lot 3 enregistre le rapport.
6. Le Lot 2 publie les remarques finales sur GitHub.

L'interface provisoire `prepare_final_remarks()` est disponible dans `integration.py`.

La connexion réelle aux modules des Lots 1 et 3 reste à réaliser avec l'équipe. Le mode intégré bloque volontairement la publication tant que cette connexion n'est pas implémentée.

## 13. Tests unitaires

Les tests sont exécutés à l'intérieur du conteneur Docker.

```powershell
docker compose exec backend python -m pytest tests/ -v
```

### Résultats obtenus

| Module | Nombre de tests |
|---|---:|
| Diff Parser | 7 |
| Sanitizer | 12 |
| Comments | 13 |
| GitHub Client et validation des diffs | 18 |
| Static Analysis | 10 |
| Webhook | 21 |
| Publisher | 13 |
| Integration | 7 |
| **Total** | **101** |

Dernier résultat obtenu :

```text
101 passed, 1 warning in 1.79s
```

Taux de réussite des tests unitaires : 100 %.

Le warning concerne une dépréciation liée à HTTPX et Starlette. Il ne bloque pas l'exécution actuelle des tests.

### Test de concurrence

Un test complémentaire a vérifié la publication simultanée de trois commentaires identiques.

Résultat observé :

- Un commentaire publié.
- Deux commentaires ignorés comme doublons.

Ce test est distinct des 101 tests unitaires.

## 14. Tests d'intégration avec GitHub

Les scénarios suivants ont été validés durant le développement sur un dépôt GitHub de démonstration.

| N° | Scénario | Résultat observé |
|---|---|---|
| 1 | Ouverture d'une PR vulnérable | 6 remarques publiées |
| 2 | Renvoi du même webhook | 6 doublons ignorés |
| 3 | Modification d'une PR | Nouvelle analyse, 8 remarques publiées |
| 4 | PR contenant du code propre | Aucune remarque |
| 5 | PR sans fichier Python | Analyse ignorée |
| 6 | PR avec plusieurs fichiers Python | 6 remarques détectées et publiées |
| 7 | Suppression de lignes | Aucune remarque sur les lignes inchangées |
| 8 | Mesure des performances | Traitement inférieur à 180 secondes |

Ces scénarios ont été exécutés avant les dernières améliorations de finition. Une validation finale sur GitHub reste nécessaire.

## 15. Performances

Une mesure effectuée sur une PR contenant trois fichiers Python et six remarques a donné les résultats suivants :

| Étape | Durée |
|---|---:|
| Récupération GitHub | 3,80 s |
| Analyse statique | 30,02 s |
| Publication et vérification des doublons | 15,45 s |
| **Temps total mesuré** | **50,32 s** |

Une autre exécution a donné un temps total de 55,38 secondes.

Ces mesures concernent uniquement le Lot 2 en mode autonome, avec des commentaires déjà présents lors de la mesure.

L'objectif global du projet est un traitement inférieur à trois minutes. Les résultats actuels sont encourageants, mais les performances des trois lots réunis devront être évaluées après leur intégration.

## 16. Limites actuelles

- Seuls les fichiers Python sont analysés.
- L'analyse statique ne garantit pas la détection de toutes les vulnérabilités.
- Semgrep utilise une configuration distante nécessitant un accès Internet.
- La validation des diffs repose principalement sur les compteurs d'ajouts et de suppressions.
- Les diffs incomplets ne sont pas reconstruits automatiquement.
- Le masquage des secrets repose sur des motifs connus et ne garantit pas une protection exhaustive.
- La prévention des doublons repose sur le commit et le contenu de la remarque.
- Un nouveau commit peut entraîner la republication de remarques précédentes.
- Les anciens commentaires ne sont pas automatiquement supprimés.
- Le verrou de concurrence est local au processus backend.
- Les tâches FastAPI en arrière-plan ne constituent pas une file de traitement persistante.
- Les dépendances Python ne sont pas encore figées à des versions précises.
- La configuration Docker actuelle est destinée au développement local.
- L'intégration réelle des agents LLM et de l'agrégation finale reste à réaliser.

## 17. Conclusion

Le Lot 2 fournit un module autonome d'intégration GitHub, d'analyse statique et de publication automatique des commentaires.

Les fonctionnalités principales ont été développées et vérifiées à travers 101 tests unitaires réussis, un test complémentaire de concurrence et huit scénarios d'intégration réalisés pendant le développement.

Le module est préparé pour être connecté aux agents LLM du Lot 1 et au système d'agrégation et de restitution du Lot 3.

Les prochaines étapes sont la validation finale avec GitHub, la publication du code sur la branche dédiée et l'intégration collective de la plateforme Reviewly.