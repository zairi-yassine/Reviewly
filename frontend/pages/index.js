import Head from "next/head";
import { useEffect, useMemo, useState } from "react";

// Je passe par une variable d'environnement pour pouvoir pointer vers un
// autre backend sans modifier le code ; en local, le port 8000 suffit.
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const LIBELLES_SEVERITE = {
  critique: "Critique",
  eleve: "Élevée",
  moyen: "Moyenne",
  faible: "Faible",
};

const LIBELLES_AGENT = {
  securite: "Sécurité",
  qualite: "Qualité",
  performance: "Performance",
  tests: "Tests",
};

// Les agents n'ont qu'un seul cerveau, le LLM OpenAI : j'affiche le mode
// tel quel, et les erreurs ci-dessous disent pourquoi un agent n'a rien rendu.
const LIBELLES_MODE = {
  llm: "Agents LLM (OpenAI)",
};

const ORDRE_SEVERITE = { critique: 0, eleve: 1, moyen: 2, faible: 3 };

const FILTRES_SEVERITE = [
  { valeur: "toutes", libelle: "Toutes" },
  { valeur: "critique", libelle: "Critique" },
  { valeur: "eleve", libelle: "Élevée" },
  { valeur: "moyen", libelle: "Moyenne" },
  { valeur: "faible", libelle: "Faible" },
];

const FILTRES_AGENT = [
  { valeur: "tous", libelle: "Tous" },
  { valeur: "securite", libelle: "Sécurité" },
  { valeur: "qualite", libelle: "Qualité" },
  { valeur: "performance", libelle: "Performance" },
  { valeur: "tests", libelle: "Tests" },
];

const CODE_EXEMPLE = `import requests

API_KEY = "valeur-secrete-en-dur"


def recuperer_utilisateurs(ids):
    resultats = []
    for id_utilisateur in ids:
        for page in range(10):
            reponse = requests.get(
                f"https://api.exemple.com/users/\${id_utilisateur}?page=\${page}",
                headers={"Authorization": f"Bearer {API_KEY}"},
            )
            resultats.append(reponse.json())
    return resultats


def calculer(expression):
    try:
        return eval(expression)
    except:
        return None


def appliquer_remise(prix, pourcentage):
    return prix * (1 - pourcentage / 100)
`;

function formaterDate(valeur) {
  const date = new Date(valeur);
  if (Number.isNaN(date.getTime())) return valeur;
  return date.toLocaleString("fr-FR", {
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function Accueil() {
  const [nomFichier, setNomFichier] = useState("exemple.py");
  const [code, setCode] = useState(CODE_EXEMPLE);
  const [rapport, setRapport] = useState(null);
  const [chargementRapport, setChargementRapport] = useState(true);
  const [aucunRapport, setAucunRapport] = useState(false);
  const [backendInjoignable, setBackendInjoignable] = useState(false);
  const [analyseEnCours, setAnalyseEnCours] = useState(false);
  const [erreurAnalyse, setErreurAnalyse] = useState("");
  const [filtreSeverite, setFiltreSeverite] = useState("toutes");
  const [filtreAgent, setFiltreAgent] = useState("tous");

  // Je charge le dernier rapport dès l'arrivée sur la page, mais je ne bloque
  // jamais la démo si le backend ne répond pas : l'utilisateur doit pouvoir
  // tenter une analyse et voir l'erreur par lui-même.
  useEffect(() => {
    let annule = false;

    async function chargerDernierRapport() {
      try {
        const reponse = await fetch(`${API_URL}/reports/latest`);
        if (annule) return;
        if (reponse.status === 404) {
          setAucunRapport(true);
        } else if (reponse.ok) {
          setRapport(await reponse.json());
        } else {
          setBackendInjoignable(true);
        }
      } catch {
        if (!annule) setBackendInjoignable(true);
      } finally {
        if (!annule) setChargementRapport(false);
      }
    }

    chargerDernierRapport();
    return () => {
      annule = true;
    };
  }, []);

  async function lancerAnalyse() {
    setAnalyseEnCours(true);
    setErreurAnalyse("");
    try {
      const reponse = await fetch(`${API_URL}/demo/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: nomFichier.trim() || "exemple.py", code }),
      });
      if (!reponse.ok) {
        throw new Error(`Réponse ${reponse.status}`);
      }
      setRapport(await reponse.json());
      setAucunRapport(false);
      setBackendInjoignable(false);
      // Je réinitialise les filtres pour que le nouveau rapport se lise en entier.
      setFiltreSeverite("toutes");
      setFiltreAgent("tous");
    } catch {
      setErreurAnalyse(
        "L'analyse a échoué. Vérifie que le backend tourne bien sur le port 8000, puis réessaie."
      );
    } finally {
      setAnalyseEnCours(false);
    }
  }

  const remarques = rapport?.remarques ?? [];

  const compteursSeverite = useMemo(() => {
    const compteurs = { toutes: remarques.length };
    for (const remarque of remarques) {
      compteurs[remarque.severite] = (compteurs[remarque.severite] ?? 0) + 1;
    }
    return compteurs;
  }, [remarques]);

  const compteursAgent = useMemo(() => {
    const compteurs = { tous: remarques.length };
    for (const remarque of remarques) {
      compteurs[remarque.agent] = (compteurs[remarque.agent] ?? 0) + 1;
    }
    return compteurs;
  }, [remarques]);

  // Je trie par sévérité décroissante puis par ligne : les problèmes les plus
  // graves se lisent en premier, et à gravité égale on suit l'ordre du fichier.
  const groupes = useMemo(() => {
    const filtrees = remarques
      .filter(
        (remarque) =>
          (filtreSeverite === "toutes" || remarque.severite === filtreSeverite) &&
          (filtreAgent === "tous" || remarque.agent === filtreAgent)
      )
      .sort(
        (a, b) =>
          (ORDRE_SEVERITE[a.severite] ?? 99) - (ORDRE_SEVERITE[b.severite] ?? 99) ||
          (a.ligne ?? 0) - (b.ligne ?? 0)
      );

    const parFichier = new Map();
    for (const remarque of filtrees) {
      const fichier = remarque.fichier || "Fichier inconnu";
      if (!parFichier.has(fichier)) parFichier.set(fichier, []);
      parFichier.get(fichier).push(remarque);
    }
    return [...parFichier.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [remarques, filtreSeverite, filtreAgent]);

  const resume = rapport?.resume;
  const totalRemarques = resume?.total ?? remarques.length;
  const critiquesEtElevees =
    (resume?.critique ?? compteursSeverite.critique ?? 0) +
    (resume?.eleve ?? compteursSeverite.eleve ?? 0);
  const fichiersConcernes =
    resume?.fichiers ?? new Set(remarques.map((remarque) => remarque.fichier)).size;

  return (
    <>
      <Head>
        <title>Reviewly — Revue de code assistée par agents</title>
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </Head>

      <header className="entete">
        <div className="conteneur entete-interieur">
          <h1>Reviewly</h1>
          <p>Revue de code assistée par agents</p>
        </div>
      </header>

      <main className="conteneur page">
        {backendInjoignable && !rapport && (
          <p className="avis" role="status">
            Le backend semble injoignable pour le moment. Tu peux quand même
            tenter une analyse de démonstration ci-dessous.
          </p>
        )}

        <section className="carte" aria-labelledby="titre-demo">
          <h2 id="titre-demo">Analyse de démonstration</h2>
          <p className="texte-secondaire">
            Colle un extrait de code, puis lance l'analyse : les agents de
            sécurité, qualité, performance et tests produisent un rapport de
            remarques.
          </p>

          <div className="champ champ-fichier">
            <label htmlFor="nom-fichier">Nom du fichier</label>
            <input
              id="nom-fichier"
              type="text"
              value={nomFichier}
              onChange={(evenement) => setNomFichier(evenement.target.value)}
              spellCheck={false}
            />
          </div>

          <div className="champ">
            <label htmlFor="code">Code à analyser</label>
            <textarea
              id="code"
              value={code}
              onChange={(evenement) => setCode(evenement.target.value)}
              spellCheck={false}
              rows={18}
            />
          </div>

          <div className="actions-demo">
            <button
              type="button"
              className="bouton-principal"
              onClick={lancerAnalyse}
              disabled={analyseEnCours}
            >
              {analyseEnCours ? "Analyse en cours…" : "Analyser"}
            </button>
            {erreurAnalyse && (
              <p className="message-erreur" role="alert">
                {erreurAnalyse}
              </p>
            )}
          </div>
        </section>

        {chargementRapport && (
          <p className="texte-secondaire chargement" role="status">
            Chargement du dernier rapport…
          </p>
        )}

        {!chargementRapport && !rapport && aucunRapport && (
          <section className="carte etat-vide">
            <p>Aucun rapport pour le moment. Lance une analyse de démonstration.</p>
          </section>
        )}

        {rapport && (
          <>
            <section aria-labelledby="titre-rapport">
              <div className="titre-rapport">
                <h2 id="titre-rapport">Rapport d'analyse</h2>
                <p className="texte-secondaire">
                  {rapport.source === "demo" ? "Analyse de démonstration" : "Dernier rapport"}
                  {rapport.date ? ` — ${formaterDate(rapport.date)}` : ""}
                </p>
              </div>

              <div className="grille-synthese">
                <div className="carte-synthese">
                  <span className="synthese-libelle">Remarques</span>
                  <span className="synthese-valeur">{totalRemarques}</span>
                </div>
                <div className="carte-synthese">
                  <span className="synthese-libelle">Critiques et élevées</span>
                  <span className="synthese-valeur">{critiquesEtElevees}</span>
                </div>
                <div className="carte-synthese">
                  <span className="synthese-libelle">Fichiers concernés</span>
                  <span className="synthese-valeur">{fichiersConcernes}</span>
                </div>
                <div className="carte-synthese">
                  <span className="synthese-libelle">Mode d'analyse</span>
                  <span className="synthese-valeur synthese-mode">
                    {LIBELLES_MODE[rapport.mode] ?? rapport.mode ?? "Non précisé"}
                  </span>
                </div>
              </div>

              {rapport.erreurs?.length > 0 && (
                <div className="erreurs-agents" role="alert">
                  <p>
                    {remarques.length === 0
                      ? "Les agents n'ont produit aucune remarque, voici pourquoi :"
                      : "Certains agents n'ont pas pu terminer leur analyse :"}
                  </p>
                  <ul>
                    {rapport.erreurs.map((erreur, index) => (
                      <li key={index}>
                        {LIBELLES_AGENT[erreur.agent] ?? erreur.agent} : {erreur.erreur}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>

            <section className="carte filtres" aria-label="Filtres des remarques">
              <div className="ligne-filtre">
                <span className="filtre-libelle">Sévérité</span>
                <div className="pilules">
                  {FILTRES_SEVERITE.map((filtre) => (
                    <button
                      key={filtre.valeur}
                      type="button"
                      className={
                        filtreSeverite === filtre.valeur ? "pilule pilule-active" : "pilule"
                      }
                      aria-pressed={filtreSeverite === filtre.valeur}
                      onClick={() => setFiltreSeverite(filtre.valeur)}
                    >
                      {filtre.libelle}
                      <span className="pilule-compteur">
                        {compteursSeverite[filtre.valeur] ?? 0}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
              <div className="ligne-filtre">
                <span className="filtre-libelle">Agent</span>
                <div className="pilules">
                  {FILTRES_AGENT.map((filtre) => (
                    <button
                      key={filtre.valeur}
                      type="button"
                      className={
                        filtreAgent === filtre.valeur ? "pilule pilule-active" : "pilule"
                      }
                      aria-pressed={filtreAgent === filtre.valeur}
                      onClick={() => setFiltreAgent(filtre.valeur)}
                    >
                      {filtre.libelle}
                      <span className="pilule-compteur">
                        {compteursAgent[filtre.valeur] ?? 0}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            </section>

            {groupes.length === 0 ? (
              <section className="carte etat-vide">
                <p>
                  {remarques.length === 0
                    ? rapport.erreurs?.length > 0
                      ? "Aucune remarque : corrige le problème ci-dessus (clé OpenAI dans le fichier .env local, réseau, quota), puis relance l'analyse."
                      : "Aucune remarque sur ce code."
                    : "Aucune remarque ne correspond aux filtres choisis."}
                </p>
              </section>
            ) : (
              groupes.map(([fichier, remarquesFichier]) => (
                <section className="carte groupe-fichier" key={fichier}>
                  <div className="groupe-entete">
                    <h3>{fichier}</h3>
                    <span className="texte-secondaire">
                      {remarquesFichier.length}{" "}
                      {remarquesFichier.length > 1 ? "remarques" : "remarque"}
                    </span>
                  </div>
                  <ul className="liste-remarques">
                    {remarquesFichier.map((remarque, index) => (
                      <li className="remarque" key={`${remarque.ligne}-${index}`}>
                        <div className="remarque-meta">
                          <span className={`badge badge-${remarque.severite}`}>
                            {LIBELLES_SEVERITE[remarque.severite] ?? remarque.severite}
                          </span>
                          <span className="badge badge-agent">
                            {LIBELLES_AGENT[remarque.agent] ?? remarque.agent}
                          </span>
                          {remarque.ligne != null && (
                            <span className="remarque-ligne">ligne {remarque.ligne}</span>
                          )}
                        </div>
                        <p className="remarque-message">{remarque.message}</p>
                        {remarque.suggestion && (
                          <pre className="remarque-suggestion">{remarque.suggestion}</pre>
                        )}
                        {remarque.detecte_par?.length > 0 && (
                          <p className="remarque-source">
                            Source : {remarque.detecte_par.join(", ")}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                </section>
              ))
            )}
          </>
        )}
      </main>
    </>
  );
}
