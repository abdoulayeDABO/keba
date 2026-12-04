# Recherche et décisions techniques — Kebaa

> Chaque décision est datée, motivée et accompagnée des alternatives écartées.
> Format inspiré des ADR (Architecture Decision Records).

## DR-001 — Extraction PDF avec PyMuPDF

- **Contexte** : `COCC.pdf` et `CODE-DE-LA-FAMILLE.pdf` sont mis en page sur deux
  colonnes. `pdftotext -layout` entrelace les colonnes et produit un texte illisible.
- **Décision** : utiliser **PyMuPDF (`fitz`)** avec extraction ordonnée des blocs.
- **Alternatives** : `pdftotext -raw` (fonctionne mais dépendance système Poppler),
  `pypdf` (gestion des colonnes insuffisante), OCR complet (inutile, texte natif présent).
- **Conséquences** : extraction pure Python, portable, rapide ; audit d'ordre de lecture
  requis sur les 6 PDF avant figement.

## DR-002 — Découpage au niveau de l'article + parent-child

- **Contexte** : les codes sont structurés en articles ; un découpage par taille fixe
  coupe les articles et nuit à la citation.
- **Décision** : 1 chunk = 1 article ; si l'article dépasse 700 tokens, découpage par
  alinéa (overlap 80) ; conservation d'un parent (article complet) pour la réponse.
- **Alternatives** : découpage par tokens (simple mais frontières juridiques perdues),
  paragraphes génériques (moins précis).
- **Conséquences** : citations exactes, meilleure complétude, index légèrement plus gros.

## DR-003 — Embeddings locaux BAAI/bge-m3 par défaut

- **Contexte** : besoin d'un modèle gratuit, multilingue et robuste en français juridique.
- **Décision** : `BAAI/bge-m3` via fastembed (1024 dims), cloud `text-embedding-3-large`.
- **Alternatives** : `multilingual-e5-large` (très bon mais préfixes obligatoires),
  `all-MiniLM-L6-v2` (léger mais qualité moindre), Cohere (coût).
- **Conséquences** : gratuit en local ; prévoir un benchmark bge-m3 vs e5-large sur le jeu
  d'évaluation ; réindexation si changement de modèle.

## DR-004 — RAG Fusion avec RRF

- **Contexte** : les questions juridiques sont souvent vagues ou formulées avec des
  synonymes ; une seule requête limite le rappel.
- **Décision** : générer 4 variantes, récupérer en dense + BM25 pour chacune, fusionner par
  **Reciprocal Rank Fusion (k=60)** avec pondération 0.6 dense / 0.4 BM25.
- **Alternatives** : requête unique (moins de rappel), HyDE (coût/latence, reporté),
  fusion par scores normalisés (sensible aux échelles).
- **Conséquences** : meilleur rappel, latence et coût maîtrisés par le plafond de 4
  variantes ; évaluation nécessaire pour valider le gain.

## DR-005 — Hybride dense + BM25

- **Contexte** : le dense excelle en sémantique, BM25 en correspondance exacte de termes
  (numéros d'articles, termes juridiques rares).
- **Décision** : hybride, `rank_bm25` en local, sparse Qdrant en production, stemmer FR.
- **Alternatives** : dense seul (perd les références exactes), BM25 seul (perd la
  sémantique).
- **Conséquences** : meilleure précision sur les numéros d'articles ; nécessite un index
  lexical maintenu.

## DR-006 — Reranker désactivé en v1

- **Contexte** : priorité au MVP et à la maîtrise des coûts/latence.
- **Décision** : interface `BaseReranker` prête, implémentation Cohere prévue, désactivée.
- **Alternatives** : Cohere dès la v1 (coût), cross-encoder local (latence CPU).
- **Conséquences** : activation ultérieure sans refactor ; cible future 20 → 5.

## DR-007 — Chroma local / Qdrant production

- **Contexte** : développement sans infra, production scalable.
- **Décision** : interface `VectorStore` commune ; Chroma en local, Qdrant en prod.
- **Alternatives** : FAISS (pas de métadonnées riches), pgvector (infra Postgres),
  Qdrant partout (service à maintenir en dev).
- **Conséquences** : deux adaptateurs à tester ; parité de métadonnées garantie par le
  modèle de données.

## DR-008 — Abstraction fournisseurs via API OpenAI-compatible

- **Contexte** : l'utilisateur veut tester local et cloud avec n'importe quel moteur.
- **Décision** : un adaptateur LLM générique OpenAI-compatible (Ollama, Groq, OpenAI,
  Mistral, Azure) ; embeddings via fastembed local ou API compatible.
- **Alternatives** : SDK natifs par fournisseur (couplage fort), LangChain (abstraction
  lourde, moins de contrôle).
- **Conséquences** : ajout d'un fournisseur = configuration, pas de code ; certains
  fournisseurs non compatibles (Anthropic natif) nécessitent un adaptateur dédié.

## DR-009 — Streaming SSE

- **Contexte** : améliorer la perception de rapidité sur des réponses longues.
- **Décision** : Server-Sent Events pour `/query`.
- **Alternatives** : réponse complète (simple), WebSocket (bidirectionnel superflu).
- **Conséquences** : compatible navigateur, simple à proxifier ; prévoir un mode JSON
  pour les clients non-streaming.

## DR-010 — Évaluation RAGAS + métriques de retrieval

- **Contexte** : mesurer objectivement la qualité avant déploiement.
- **Décision** : jeu de 30-50 questions ; Hit@k, MRR, NDCG@k ; RAGAS (fidélité,
  pertinence, citations).
- **Alternatives** : évaluation humaine seule (coûteuse), DeepEval (alternative),
  custom (plus de travail).
- **Conséquences** : rapport reproductible ; nécessite des réponses de référence de qualité.

## DR-011 — Python 3.12

- **Contexte** : `.python-version` indiquait 3.14, mais fastembed, Chroma et Qdrant ne
  garantissent pas encore le support.
- **Décision** : cibler **Python 3.12**.
- **Alternatives** : 3.14 (risque d'incompatibilité), 3.11 (stable mais plus ancien).
- **Conséquences** : compatibilité maximale de l'écosystème RAG.

## DR-012 — Séparation spec / code

- **Contexte** : développement piloté par la spécification, approche professionnelle.
- **Décision** : `spec.md` → `plan.md` → `tasks.md` → implémentation ; contrats d'API
  avant code.
- **Alternatives** : développement direct (rapide mais dette).
- **Conséquences** : meilleure traçabilité, revues plus simples, moins de reprises.

## DR-013 — COCC : deux textes parallèles (`ARTICLE X` et `ARTICLE X AU/DCG`)

- **Contexte** : l'audit a montré que le COCC contient 196 articles annotés `AU/DCG`
  (Acte uniforme / Droit commercial général), en plus des articles d'origine. Ce sont des
  textes distincts, pas des doublons.
- **Décision** : conserver les deux, avec un champ `reference` (`AU/DCG`) et un
  `article_id` distinct (`cocc:69` vs `cocc:69@AU/DCG`).
- **Alternatives** : ignorer les variantes (perte de contenu), les fusionner (mélange
  juridique dangereux).
- **Conséquences** : le corpus réel est plus riche que prévu ; filtrage possible par
  variante.

## DR-014 — Sous-articles et numéros répétés

- **Contexte** : le Code pénal utilise `431-1` … `431-65` ; l'avant-projet OHADA contient
  deux `Article 86` (erreur de numérotation de la source).
- **Décision** : supporter les sous-articles dans la normalisation (`431-1`, `431 - 3`) ;
  ajouter un champ `occurrence` pour disambiguïser les numéros réellement répétés.
- **Alternatives** : ignorer les sous-articles (perte), suffixer arbitrairement `bis`
  (fausse l'information).
- **Conséquences** : `article_id` unique garanti ; citation fidèle à la source.

## DR-015 — Pagination PDF vs pagination imprimée

- **Contexte** : l'audit détecte la pagination imprimée à 100 % ; elle est égale à la page
  PDF sur ce corpus, mais ce n'est pas garanti pour de futurs documents.
- **Décision** : stocker `pdf_page` (canonique, pour le lien PDF) et `printed_page`
  (si détectée, pour la citation).
- **Alternatives** : ne stocker qu'un seul champ (ambigu à terme).
- **Conséquences** : citations robustes et liens PDF corrects.

## DR-016 — Base relationnelle pour l'état

- **Contexte** : conversations, feedback 90 j, runs d'éval et état d'ingestion ne peuvent
  pas vivre dans le vector store.
- **Décision** : SQLite en local, Postgres en production, via une interface `Storage`.
- **Alternatives** : fichiers JSON (fragile, concurrence), Redis (pas de requêtes
  relationnelles), tout en mémoire (perte au redémarrage).
- **Conséquences** : persistance fiable, requêtes d'analyse, sauvegardes.

## DR-017 — Défense contre la prompt injection

- **Contexte** : le contexte récupéré et les questions utilisateur peuvent contenir des
  instructions malveillantes.
- **Décision** : délimiter le contexte comme donnée non fiable, consignes système
  prioritaires, taille d'entrée bornée, ne jamais exécuter d'instruction issue du corpus.
- **Alternatives** : filtrage par mots-clés (contournable), aucune défense (risqué).
- **Conséquences** : prompt plus explicite ; tests d'injection dans l'évaluation.

## DR-018 — Repli de latence et de fournisseur

- **Contexte** : RAG Fusion multiplie les appels ; un fournisseur peut être lent ou
  indisponible.
- **Décision** : budget de latence par étape, bascule en requête unique si dépassement,
  chaîne de repli LLM (Groq → OpenAI → Ollama).
- **Alternatives** : attendre indéfiniment (mauvaise UX), abandonner (service indisponible).
- **Conséquences** : meilleure résilience ; à instrumenter dans Langfuse.

## DR-019 — Audit qualité comme artefact

- **Contexte** : l'audit a révélé des cas non anticipés (AU/DCG, sous-articles, doublons).
- **Décision** : conserver `data-quality-report.md` et rejouer le script à chaque
  évolution du corpus.
- **Alternatives** : audit unique jetable (régressions invisibles).
- **Conséquences** : garde-fou de qualité des données, base des tests de non-régression.

## Synthèse des paramètres retenus

| Paramètre | Valeur |
|---|---|
| Chunk size / overlap | 700 / 80 tokens |
| Variantes RAG Fusion | 4 |
| Top-k par variante | 5 dense + 5 BM25 |
| Fusion | RRF k=60 |
| Poids dense / BM25 | 0.6 / 0.4 |
| Top-n final | 10 |
| Seuil de pertinence | 0.25 (à calibrer) |
| Embedding local | BAAI/bge-m3 |
| Embedding cloud | text-embedding-3-large |
| LLM local / cloud | Ollama / Groq |
| Température | 0 |
| Rerank | désactivé (interface prête) |
| Rétention conversations | 90 jours |
| Unicité article | `number` + `reference` + `occurrence` |
| Pagination | `pdf_page` (canonique) + `printed_page` |
| Persistance | SQLite local / Postgres prod |
| Manifeste d'index | modèle + dimension + hash corpus + version chunker |
