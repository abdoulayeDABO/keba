# Spécification — Assistant juridique sénégalais (Kebaa)

> Identifiant : `001-assistant-juridique-sn`
> Statut : à valider
> Version : 0.1.0
> Date : 2026-12-04

## 1. Vue d'ensemble

Kebaa est un assistant conversationnel francophone qui répond à des questions sur le
droit sénégalais en se fondant **uniquement** sur un corpus de codes indexé localement.
Chaque réponse est accompagnée des articles sources (code, page, URL) et d'un
avertissement juridique.

Le système est **agnostique du fournisseur** : LLM, embeddings et base vectorielle sont
interchangeables par configuration (local en développement, cloud en production).

## 2. Objectifs

- Permettre à tout public de trouver rapidement l'information juridique pertinente.
- Citer systématiquement les articles, pages et sources.
- Refuser explicitement de répondre hors corpus plutôt que d'halluciner.
- Fonctionner en local gratuitement et en production avec une qualité maximale.
- Offrir une base évaluable et maintenable (spec-driven).

## 3. Non-objectifs (hors périmètre v1)

- Donner un conseil juridique personnalisé ou une consultation.
- Remplacer un avocat, un notaire ou une juridiction.
- Couvrir la jurisprudence, la doctrine ou les textes non fournis.
- Support du wolof ou de l'anglais.
- Upload de documents par les utilisateurs.
- Reranking actif (interface prévue, désactivée).
- Authentification complète multi-utilisateurs (seule une clé admin est prévue).

## 4. Utilisateurs et personas

| Persona | Besoin principal |
|---|---|
| Grand public | Comprendre une règle de droit en langage clair, avec la source. |
| Juriste / avocat | Retrouver un article précis et sa référence exacte. |
| Étudiant en droit | Explorer les codes et comprendre les articles. |
| Entreprise (RH/juridique) | Vérifier une obligation légale et sa source. |
| Administration publique | Répondre à des usagers à partir des textes. |

## 5. Récits utilisateurs et critères d'acceptation

### US1 — Poser une question juridique (P1)

**En tant qu'** utilisateur, **je veux** poser une question en français **afin d'** obtenir
une réponse sourcée.

- **CA1.1** Étant donné une question couverte par le corpus, quand je l'envoie, alors la
  réponse contient une synthèse, au moins une citation `[Article X — Code Y]` et les
  extraits sources.
- **CA1.2** Chaque citation contient le numéro d'article, le nom du code, la page et
  l'URL source lorsque disponibles.
- **CA1.3** La réponse est en français et se termine par l'avertissement juridique.
- **CA1.4** La réponse est diffusée en streaming (SSE).

### US2 — Obtenir un refus honnête (P1)

**En tant qu'** utilisateur, **je veux** être informé quand l'information n'est pas dans
le corpus **afin de** ne pas être induit en erreur.

- **CA2.1** Étant donné une question hors corpus, quand je l'envoie, alors la réponse
  indique explicitement que l'information n'est pas trouvée dans les textes indexés.
- **CA2.2** Aucune citation inventée n'est produite.
- **CA2.3** Le système propose une reformulation ou une orientation.

### US3 — Filtrer par code (P2)

**En tant qu'** utilisateur, **je veux** restreindre la recherche à un ou plusieurs codes
**afin d'** obtenir une réponse ciblée.

- **CA3.1** Le front liste les codes disponibles via `GET /api/v1/codes`.
- **CA3.2** La requête accepte un filtre `codes[]`.
- **CA3.3** Les résultats respectent strictement le filtre.

### US4 — Consulter les sources (P1)

**En tant qu'** utilisateur, **je veux** voir les passages sources et ouvrir le PDF **afin
de** vérifier l'information.

- **CA4.1** Chaque citation affiche l'article, le code, la page et un lien vers le PDF.
- **CA4.2** Le passage source exact est affiché.
- **CA4.3** Les documents `projet` (non en vigueur) sont signalés visuellement.

### US5 — Conversation multi-tours (P2)

**En tant qu'** utilisateur, **je veux** poser des questions de suivi **afin d'** affiner
ma recherche sans tout répéter.

- **CA5.1** Le système reformule la question à partir de l'historique avant retrieval.
- **CA5.2** L'historique est borné (fenêtre configurable) pour maîtriser le coût.
- **CA5.3** Une nouvelle conversation peut être démarrée.

### US6 — Donner un feedback (P3)

**En tant qu'** utilisateur, **je veux** noter une réponse (👍/👎) **afin d'** améliorer le
service.

- **CA6.1** `POST /api/v1/feedback` enregistre la note, l'identifiant de réponse et un
  commentaire optionnel.
- **CA6.2** Le feedback est anonyme et conservé 90 jours.

### US7 — Ingérer / mettre à jour le corpus (P2, admin)

**En tant qu'** administrateur, **je veux** lancer l'ingestion **afin de** mettre à jour
l'index.

- **CA7.1** `POST /api/v1/ingest` est protégé par une clé admin.
- **CA7.2** Seuls les fichiers modifiés (hash) sont retraités.
- **CA7.3** Le rapport d'ingestion indique documents traités, articles extraits, chunks
  créés et erreurs.

### US8 — Évaluer la qualité (P3, admin)

**En tant qu'** administrateur, **je veux** lancer l'évaluation **afin de** mesurer la
qualité avant déploiement.

- **CA8.1** `POST /api/v1/eval` lance le jeu de 30 à 50 questions.
- **CA8.2** Le rapport contient Hit@k, MRR, NDCG@k, fidélité, pertinence et exactitude des
  citations.
- **CA8.3** Les résultats sont horodatés et comparables entre exécutions.

## 6. Exigences fonctionnelles

### 6.1 Ingestion

- **FR-001** Charger les PDF présents dans `data/raw` et associer chaque fichier à son URL
  via `data/raw/sources.txt`.
- **FR-002** Extraire le texte avec **PyMuPDF** en préservant l'ordre de lecture des
  documents multi-colonnes.
- **FR-003** Nettoyer : en-têtes/pieds, numéros de page, mentions de copyright, césures de
  fin de ligne, espaces parasites.
- **FR-004** Exclure les sommaires et tables des matières de l'index de réponse ; les
  indexer séparément pour la navigation. La détection repose sur un titre isolé
  (`SOMMAIRE`) ou des lignes à points de conduite, **pas** sur la simple présence du mot
  « sommaire » dans le texte (faux positifs constatés).
- **FR-005** Détecter les articles selon les motifs : `Article L.<n>`, `Article <n>`,
  `Article <n>er`, `ARTICLE PREMIER`, `Article L. premier`, `Article R.<n>`,
  `Article LO.<n>`, ainsi que les **sous-articles** `431-1`, `431 - 3` et les variantes
  `ARTICLE <n> AU/DCG` (COCC).
- **FR-006** Extraire la hiérarchie (code, livre, titre, chapitre, section) quand elle est
  détectable, ainsi que la variante de référence (`AU/DCG`) lorsqu'elle existe.
- **FR-007** Conserver pour chaque document : nom, code, URL source, date de téléchargement,
  version/date du texte, hash, statut (`en_vigueur` / `projet`), nombre de pages.
- **FR-008** Réingestion incrémentale par hash de fichier.
- **FR-009** Produire `data/processed/<code>.jsonl` et un Markdown lisible par document,
  avec `reference`, `occurrence`, `pdf_page` et `printed_page`.
- **FR-010** Traiter l'avant-projet OHADA avec `statut=projet`.

### 6.2 Chunking

- **FR-011** Un chunk correspond à un article ; si l'article dépasse la taille cible, le
  découper par alinéa avec chevauchement.
- **FR-012** Taille cible 700 tokens, chevauchement 80 tokens, mesurés avec le tokenizer du
  modèle d'embedding.
- **FR-013** Préfixer chaque chunk du contexte hiérarchique (code / titre / chapitre).
- **FR-014** Implémenter la stratégie parent-document : chunks enfants (alinéas) pour la
  recherche, article parent pour la réponse.
- **FR-015** Métadonnées de chunk : `code`, `livre`, `titre`, `chapitre`, `article`,
  `alinea`, `page`, `source_url`, `statut`, `document_id`, `parent_id`.
- **FR-016** Tableaux et annexes : chunk dédié avec `type=tableau|annexe`.

### 6.3 Embeddings et index

- **FR-017** Support d'embeddings locaux (fastembed, défaut `BAAI/bge-m3`) et cloud
  (`text-embedding-3-large` par défaut), interchangeables par configuration.
- **FR-018** Normalisation L2 des vecteurs.
- **FR-019** Préfixes `query:`/`passage:` appliqués automatiquement selon le modèle.
- **FR-020** Cache d'embeddings SQLite, clé = hash(texte + modèle + version).
- **FR-021** Index versionné par modèle d'embedding ; changement de modèle ⇒ réindexation.
- **FR-022** Stockage : Chroma en local, Qdrant en production, via une interface commune.
- **FR-023** Index BM25 construit à partir des chunks (rank_bm25 local, sparse Qdrant en
  production).

### 6.4 Retrieval — RAG Fusion

- **FR-024** Générer 4 variantes de la requête avec un petit LLM rapide (plafond 4).
- **FR-025** Pour chaque variante, récupérer le top 5 en dense et en BM25.
- **FR-026** Fusionner avec Reciprocal Rank Fusion (k=60), pondération 0.6 dense / 0.4 BM25.
- **FR-027** Dédupliquer les passages après fusion.
- **FR-028** Retenir le top 10 final (top_n configurable).
- **FR-029** Appliquer les filtres de métadonnées (`codes`, `statut`, éventuellement date).
- **FR-030** Étendre les acronymes/synonymes juridiques (CDT, COCC, CENA, etc.).
- **FR-031** Appliquer un seuil de pertinence ; si aucun passage ne le dépasse, déclencher
  le refus (FR-041).
- **FR-032** Retourner l'article parent complet pour chaque passage retenu.
- **FR-033** Ne pas utiliser HyDE en v1.

### 6.5 Génération

- **FR-034** Construire le prompt avec les passages sources et leurs métadonnées (Jinja
  versionné).
- **FR-035** Répondre en synthèse + citations + extraits, en français (langue de la
  question).
- **FR-036** Ton vulgarisé par défaut, option technique.
- **FR-037** Reformuler la question à partir de l'historique en mode multi-tours.
- **FR-038** Vérifier après génération que chaque citation existe dans l'index.
- **FR-039** Ajouter l'avertissement juridique en bas de chaque réponse.
- **FR-040** Diffuser la réponse en streaming SSE.
- **FR-041** Refuser explicitement si les sources sont insuffisantes ou hors corpus.
- **FR-042** Température 0 par défaut ; paramètres LLM configurables.

### 6.6 API et frontend

- **FR-043** Exposer `POST /api/v1/query`, `GET /api/v1/health`, `GET /api/v1/codes`,
  `POST /api/v1/ingest`, `POST /api/v1/feedback`, `POST /api/v1/eval`.
- **FR-044** Protéger `/ingest` et `/eval` par une clé API admin.
- **FR-045** Appliquer une limitation de débit basique par IP.
- **FR-046** Restreindre le CORS à localhost et au domaine de production.
- **FR-047** Frontend React/Next : chat multi-tours, sélection des codes, sources avec lien
  PDF, historique, export, feedback.
- **FR-048** Interface responsive mobile.

### 6.7 Évaluation

- **FR-049** Jeu de 30 à 50 questions avec réponses de référence.
- **FR-050** Calculer Hit@k, MRR, NDCG@k pour le retrieval.
- **FR-051** Calculer fidélité, pertinence et exactitude des citations via RAGAS.
- **FR-052** Mesurer latence (p50/p95) et coût par requête.
- **FR-053** Stocker le feedback utilisateur pour analyse.

### 6.8 Stockage, robustesse et exploitation

- **FR-054** Persister conversations, feedback, runs d'évaluation et état d'ingestion dans
  une base relationnelle : **SQLite en local, Postgres en production**.
- **FR-055** Maintenir un **manifeste d'index** (`index_manifest.json`) : modèle d'embedding,
  dimension, hash du corpus, version du chunker, paramètres de retrieval.
- **FR-056** Se prémunir contre la **prompt injection** : le contexte récupéré est une
  donnée non fiable, délimité et jamais interprété comme instruction ; validation et
  taille maximale des entrées utilisateur.
- **FR-057** Définir un **budget de latence par étape** ; si la génération des variantes
  dépasse le budget, basculer automatiquement en requête unique (RAG Fusion dégradé).
- **FR-058** Définir une **chaîne de repli** entre fournisseurs LLM (ex. Groq → OpenAI →
  Ollama) en cas d'échec ou de timeout.
- **FR-059** Conserver les sommaires et tables des matières dans un **index de navigation
  séparé**, sans participation à la génération.
- **FR-060** Conserver le rapport d'audit `data-quality-report.md` comme artefact de
  référence et le régénérer à chaque évolution du corpus.
- **FR-061** Disambigüer les numéros d'articles répétés dans la source via `occurrence`
  (ex. OHADA `Article 86` présent deux fois) et distinguer les variantes de référence
  (`AU/DCG`) des doublons.
- **FR-062** Conserver `pdf_page` (canonique) et `printed_page` (si détectée) séparément
  pour les citations et les liens PDF.

## 7. Exigences non fonctionnelles

- **NFR-001 Performance** : latence p95 < 6 s pour une question (hors streaming initial).
- **NFR-002 Disponibilité** : service disponible 99 % en production.
- **NFR-003 Sécurité** : aucun secret en Git ; secrets via `.env` / GitHub Secrets.
- **NFR-004 Confidentialité** : logs anonymisés ; rétention conversations 90 jours.
- **NFR-005 Portabilité** : local ↔ cloud sans changement de code métier.
- **NFR-006 Coût** : 0 € en local ; infra production < 50 €/mois hors API.
- **NFR-007 Observabilité** : logs structurés + Langfuse.
- **NFR-008 Maintenabilité** : interfaces découplées, tests unitaires et d'intégration.
- **NFR-009 Reproductibilité** : ingestion et index versionnés, configuration explicite.
- **NFR-010 Accessibilité** : interface mobile et lisible en français.
- **NFR-011 Exactitude** : taux de citations valides ≥ 95 % ; fidélité RAGAS ≥ 0,90.
- **NFR-012 Rappel retrieval** : Hit@5 ≥ 0,90 sur le jeu d'évaluation.
- **NFR-013 Persistance** : conversations, feedback et état d'ingestion survivent à un
  redémarrage ; base relationnelle sauvegardée.
- **NFR-014 Qualité des données** : ≥ 95 % des articles attendus détectés par code,
  mesuré par `data-quality-report.md`.
- **NFR-015 Sécurité des entrées** : aucune injection de prompt ne doit modifier les
  consignes système ni provoquer de fuite de contexte.

## 8. Données et périmètre du corpus

| Code | Fichier | Pages | Statut |
|---|---|---|---|
| Code du travail | `codedutravail.pdf` | 78 | en_vigueur |
| Code pénal | `codepenal.pdf` | 108 | en_vigueur |
| Code de la famille | `CODE-DE-LA-FAMILLE.pdf` | 109 | en_vigueur |
| COCC | `COCC.pdf` | 102 | en_vigueur |
| Code électoral (partie législative) | `Code_electoral_partie_legislative.pdf` | 115 | en_vigueur |
| Avant-projet OHADA droit du travail | `avant-projet-acte-uniforme-ohada-droit-du-travail.pdf` | 67 | projet |

Total : ~579 pages. Texte natif extractible, pas d'OCR requis en v1.

**Audit réel (spike, `data-quality-report.md`)** : 3 230 titres d'articles détectés,
3 229 uniques, 1 doublon source (OHADA `Article 86`). Le COCC contient 196 variantes
`AU/DCG` à traiter comme des textes distincts. Pagination imprimée = pagination PDF sur
ce corpus (à confirmer avec PyMuPDF).

## 9. Hypothèses

- Les PDF restent accessibles et lisibles (pas de scan dégradé).
- Les URLs de `sources.txt` correspondent aux fichiers locaux.
- Un petit LLM rapide est disponible pour générer les variantes de requête.
- Le réseau autorise le téléchargement du modèle d'embedding local au premier lancement.
- Les droits de rediffusion seront vérifiés avant mise en production publique.

## 10. Dépendances

- Python 3.12, `uv`.
- PyMuPDF, fastembed, openai (compatible), chromadb, qdrant-client, rank_bm25, FastAPI,
  Jinja2, RAGAS, Langfuse.
- Node.js pour le frontend Next.js.
- Docker / Docker Compose.

## 11. Risques et parades

| Risque | Impact | Parade |
|---|---|---|
| Extraction multi-colonnes incorrecte | Réponses fausses | PyMuPDF + audit d'ordre de lecture |
| Articles mal détectés | Chunks incohérents | Audit des motifs + tests de non-régression |
| Hallucinations | Confiance dégradée | Ancrage strict + vérification des citations |
| Dérive de coût LLM | Budget dépassé | Plafond variantes, cache, modèles économiques |
| Droits de rediffusion | Risque juridique | Vérification avant prod, mode interne possible |
| Incompatibilité Python 3.14 | Blocage d'installation | Cible Python 3.12 |
| Fuite de secrets | Compromission | Révocation + `.gitignore` + scan |

## 12. Indicateurs de succès

- Hit@5 ≥ 0,90 sur le jeu d'évaluation.
- Exactitude des citations ≥ 95 %.
- Fidélité RAGAS ≥ 0,90.
- Taux de refus corrects ≥ 95 % sur les questions hors corpus.
- Latence p95 < 6 s.
- 100 % des réponses contiennent l'avertissement juridique.

## 13. Questions ouvertes

Aucune question bloquante : les décisions sont consignées dans `plan.md` et `research.md`.
