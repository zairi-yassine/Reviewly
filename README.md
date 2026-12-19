# Reviewly

Plateforme de revue de code assistée par agents LLM (projet PFA).

Quand une Pull Request Python est ouverte sur un dépôt autorisé, Reviewly
récupère les fichiers modifiés, les analyse avec des outils statiques
(Bandit, Semgrep) et quatre agents spécialisés (Sécurité, Qualité,
Performance, Tests), fusionne les remarques sans doublons, publie les
commentaires directement sur les lignes de la PR et produit un rapport
consultable dans une interface web.

## Architecture

```
GitHub (Pull Request)
        |
        | webhook signé (HMAC-SHA256)
        v
Backend FastAPI -------------------------------------------------+
  1. Vérifie la signature et le dépôt autorisé                   |
  2. Récupère les fichiers Python et leurs diffs (API GitHub)    |
  3. Analyse statique : Bandit + Semgrep (lignes ajoutées)       |
  4. Quatre agents en parallèle (graphe LangGraph)               |
       Sécurité | Qualité | Performance | Tests                  |
  5. Agrégation : déduplication, sévérité maximale, sources      |
  6. Nettoyage des secrets éventuels (sanitizer)                 |
  7. Publication des commentaires sur la PR (anti-doublons)      |
  8. Sauvegarde du rapport (dernier rapport, JSON)               |
        |                                                        |
        v                                                        |
Interface Next.js (http://localhost:3000) <----------------------+
  Rapport groupé par fichier, filtres par sévérité et par agent,
  démonstration sans GitHub (coller du code, analyser)
```

Toutes les sources produisent des remarques dans le même format :

```json
{
  "fichier": "app.py",
  "ligne": 12,
  "agent": "securite",
  "severite": "critique",
  "message": "Utilisation de eval() : le code reçu est exécuté tel quel.",
  "suggestion": "Remplacer par une analyse explicite des données.",
  "detecte_par": ["agent-securite-llm"]
}
```

Le champ `detecte_par` indique la provenance exacte de chaque remarque :
`bandit`, `semgrep` ou `agent-<nom>-llm`.

## Les trois lots

- **Lot 1 — Agents et orchestration** : les quatre agents, le graphe
  LangGraph qui les lance en parallèle, l'isolation des erreurs (un
  agent qui plante n'empêche pas les trois autres) et la validation
  stricte des réponses du LLM.
- **Lot 2 — Intégration GitHub** (Maryem Mafrouz) : webhook signé,
  récupération du code des PR, analyse statique Bandit/Semgrep,
  publication des commentaires sans doublons, protection des secrets.
  Documentation détaillée : [docs/LOT2_GITHUB_INTEGRATION.md](docs/LOT2_GITHUB_INTEGRATION.md).
- **Lot 3 — Interface et rapport** : agrégation/déduplication des
  remarques, rapport sauvegardé, interface Next.js avec filtres et
  démonstration intégrée.

## Démarrage rapide (Docker)

```bash
cp .env.example .env   # remplir les valeurs, voir ci-dessous
docker compose up --build
```

- Interface : http://localhost:3000
- API : http://localhost:8000 (documentation interactive sur `/docs`)

Les agents ont un seul cerveau : le LLM OpenAI. Mettez votre clé dans
le fichier `.env` local (`OPENAI_API_KEY=...`, jamais dans Git) avant
de lancer la démonstration : sans clé, sans réseau ou quota épuisé, les
agents ne rendent pas de remarques et le rapport affiche l'erreur de
chaque agent au lieu d'un résultat vide silencieux. La démonstration
dans l'interface ne demande ni GitHub ni ngrok : collez du code Python
et cliquez sur « Analyser ».

Pour recevoir les vrais webhooks GitHub en local, activez le profil
ngrok et configurez le webhook du dépôt vers l'URL publique obtenue :

```bash
docker compose --profile webhook up --build
```

## Démarrage local sans Docker

Backend (Python 3.11 ou plus) :

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows ; sous Linux : source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (Node 20) :

```bash
cd frontend
npm install
npm run dev
```

## Variables d'environnement

| Variable | Rôle | Obligatoire |
|---|---|---|
| `OPENAI_API_KEY` | Clé des agents LLM, dans le `.env` local uniquement. Sans elle, les agents ne rendent aucune remarque et le rapport affiche l'erreur. | Oui, pour les agents et la démo |
| `OPENAI_MODEL` | Modèle utilisé par les agents (défaut `gpt-4o-mini`). | Non |
| `REVIEWLY_MODE` | `integrated` (défaut) ou `standalone` (analyse statique seule). | Non |
| `GITHUB_TOKEN` | Lecture des PR et publication des commentaires. | Webhook |
| `GITHUB_WEBHOOK_SECRET` | Vérification de la signature des webhooks. | Webhook |
| `GITHUB_ALLOWED_REPOS` | Dépôts autorisés, séparés par des virgules (`owner/repo`). | Webhook |
| `NGROK_AUTHTOKEN` | Tunnel public vers le backend local. | Webhook local |
| `DATABASE_URL` | Connexion PostgreSQL du service `db`. | Non |

Les secrets vivent uniquement dans le fichier `.env` local, jamais dans
le dépôt.

## API

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | État du backend et mode courant |
| `POST` | `/demo/analyze` | Analyse un fichier collé (`{"filename", "code"}`), sans GitHub |
| `GET` | `/reports/latest` | Dernier rapport de revue (démo ou webhook) |
| `POST` | `/webhook` | Réception des événements Pull Request GitHub |

## Tests

```bash
cd backend
python -m pytest tests -q
```

La suite couvre le webhook, le client GitHub, l'analyse statique, la
publication, les quatre agents (réponses LLM simulées, clé absente,
échecs d'appel), l'isolation des erreurs, la déduplication et l'API de
démonstration.

## Limites connues

- Les agents dépendent entièrement de l'API OpenAI : sans
  `OPENAI_API_KEY`, sans réseau ou quota épuisé, ils ne rendent aucune
  remarque. Le rapport affiche alors l'erreur de chaque agent. Dans le
  flux webhook, l'analyse statique Bandit/Semgrep continue de
  fonctionner et ses remarques sont quand même publiées.
- Chaque agent envoie au modèle le début des fichiers modifiés
  (6 000 caractères par fichier) et valide strictement la réponse :
  fichier connu, ligne existante, sévérité reconnue. Toute remarque
  invalide est rejetée.
- Seul le dernier rapport est conservé (mémoire + fichier JSON). Il n'y
  a pas encore d'historique ni de tableau de bord statistique.
- La pertinence des remarques (taux de faux positifs, temps gagné) n'a
  pas encore été mesurée sur un jeu de PR de test ; c'est le travail
  d'évaluation restant, pas un résultat acquis.
- L'analyse statique ne retient que les remarques situées sur les
  lignes ajoutées par la PR, et seuls les fichiers Python sont revus.
