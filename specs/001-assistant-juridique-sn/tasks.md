# Tâches — Kebaa

> Généré depuis `spec.md` et `plan.md`. Cocher au fur et à mesure.
> Convention : `Txxx` + exigences liées (`FR-*`, `NFR-*`).

## Phase P0 — Socle projet

- [ ] **T001** Créer `requirements.txt` (Python 3.12) avec dépendances : fastapi,
      uvicorn, pydantic, pydantic-settings, pymupdf, fastembed, openai, chromadb,
      qdrant-client, rank_bm25, jinja2, ragas, langfuse, httpx, pytest.
      → `NFR-005`, `NFR-008`
- [ ] **T002** Charger `config/*.yaml` + `.env` dans les modules concernés
      (`generation/llm_client.py`, `retrieval/hybrid_retriever.py`), sélection par
      `APP_ENV`.
      → `FR-017`, `NFR-005`
- [ ] **T003** Créer `config/llm_config.yaml` et `config/retriever_config.yaml`.
      → `FR-017`, `FR-024`, `FR-026`
- [ ] **T004** Créer `.env.example`, compléter `.gitignore` (secrets, index, processed,
      node_modules, `.next`).
      → `NFR-003`
- [ ] **T005** Mettre en place un `Makefile` (`test`, `lint`, `ingest`, `eval`).
      → `NFR-008`
- [ ] **T006** Persistance relationnelle (conversations, feedback, ingestion, éval) :
      **différée**, hors arborescence initiale.
      → `FR-054`, `NFR-013`
- [ ] **T007** Pre-commit local (`ruff`, `mypy`, `gitleaks`, `yamllint`) — pas de CI.
      → `NFR-003`
- [x] **T008** Spike d'audit des données (`scripts/spike_data_audit.py`) et
      `data-quality-report.md` : 3 230 titres, 3 229 uniques, cas AU/DCG et sous-articles
      identifiés. À rejouer avec PyMuPDF.
      → `FR-060`, `NFR-014`

## Phase P1 — Ingestion

- [x] **T010** `ingestion/loader.py` : scanner `data/raw`, lire `sources.txt`, calculer
      le SHA-256, associer URL ↔ fichier.
      → `FR-001`, `FR-007`
- [x] **T011** Extraction PyMuPDF page par page avec ordre de lecture.
      → `FR-002`
- [x] **T012** `ingestion/cleaner.py` : retirer en-têtes/pieds, `page X/Y`, copyright,
      corriger les césures et espaces.
      → `FR-003`
- [x] **T013** Détecter et exclure les sommaires / tables des matières de l'index de
      réponse ; les stocker séparément.
      → `FR-004`
- [x] **T014** `chunking/chunker.py` : détection des articles (`Article L.<n>`,
      `Article <n>`, `Article <n>er`, `ARTICLE PREMIER`, `Article L. premier`,
      `Article R.<n>`, `Article LO.<n>`).
      → `FR-005`
- [x] **T015** `chunking/metadata_tagger.py` : hiérarchie code/livre/titre/chapitre/
      section, page, statut, URL.
      → `FR-006`, `FR-007`
- [x] **T016** `chunking/chunker.py` : découpage article → alinéas si > 700 tokens,
      overlap 80, parent-child.
      → `FR-011`, `FR-012`, `FR-014`
- [x] **T017** Préfixe de contexte par chunk.
      → `FR-013`
- [x] **T018** Gérer tableaux/annexes en chunks `type=tableau|annexe`.
      → `FR-016`
- [x] **T019** Écrire `data/processed/<code>.jsonl` + `<code>.md`.
      → `FR-009`
- [x] **T020** Tagger l'avant-projet OHADA `statut=projet`.
      → `FR-010`
- [x] **T021** Ingestion incrémentale par hash (skip si inchangé).
      → `FR-008`
- [ ] **T022** Tests unitaires : nettoyage, détection d'articles, chunking, cas 2
      colonnes. Snapshot des chunks des 6 codes.
      → `NFR-008`, `NFR-009`
- [x] **T023** Supporter les sous-articles (`431-1`, `431 - 3`) et les variantes
      `ARTICLE X AU/DCG` (`reference`).
      → `FR-005`, `FR-006`
- [x] **T024** Disambiguïser les numéros répétés dans la source via `occurrence`
      (ex. OHADA `Article 86`).
      → `FR-061`
- [x] **T025** Stocker `pdf_page` et `printed_page` séparément, dans les chunks et les
      citations.
      → `FR-062`
- [x] **T026** Tests de non-régression de la détection de sommaire : ne pas exclure
      « contrôle sommaire » ni « sommaires, d'enlèvement ».
      → `FR-004`
- [x] **T027** Tests golden : seuils de détection par code (≥ 95 %), COCC 196 AU/DCG,
      pénal 431-1…431-65, OHADA double 86.
      → `NFR-014`

## Phase P2 — Embeddings & index

- [ ] **T030** `embedding/base_embedder.py` : interface commune.
      → `FR-017`
- [ ] **T031** `embedding/local_embedder.py` : fastembed, `BAAI/bge-m3`, L2, préfixes.
      → `FR-017`, `FR-018`, `FR-019`
- [ ] **T032** `embedding/openai_embedder.py` : API compatible, `text-embedding-3-large`.
      → `FR-017`
- [ ] **T033** `embedding/embedding_cache.py` : SQLite, clé hash(texte+modèle).
      → `FR-020`
- [ ] **T034** `indexing/base_store.py` : interface VectorStore (`upsert`, `search`,
      `delete`, `stats`).
      → `FR-022`
- [ ] **T035** `indexing/chroma_store.py` : collection versionnée, distance cosinus.
      → `FR-022`, `FR-021`
- [ ] **T036** `indexing/qdrant_store.py` : dense + sparse, payload, filtres.
      → `FR-022`, `FR-023`
- [ ] **T037** `indexing/bm25_index.py` : `rank_bm25` + tokenizer/stemmer FR.
      → `FR-023`
- [ ] **T038** `scripts/build_index.py` : orchestration ingestion → embeddings → index.
      → `FR-022`
- [ ] **T039** Tests : cache, parité Chroma/Qdrant, normalisation, versionnement.
- [ ] **T040** Générer `index_manifest.json` (modèle, dimension, hash corpus, version
      chunker, paramètres).
      → `FR-055`

## Phase P3 — Retrieval (RAG Fusion)

- [ ] **T050** `retrieval/retriever.py` : recherche dense top-k avec filtres.
      → `FR-025`, `FR-029`
- [ ] **T051** `retrieval/query_variants.py` : 4 variantes via petit LLM, plafond.
      → `FR-024`
- [ ] **T052** `retrieval/hybrid_retriever.py` : dense + BM25 par variante.
      → `FR-025`
- [ ] **T053** `retrieval/fusion.py` : RRF k=60, poids 0.6/0.4, déduplication.
      → `FR-026`, `FR-027`
- [ ] **T054** Sélection top_n final + seuil de pertinence + signal de refus.
      → `FR-028`, `FR-031`
- [ ] **T055** Expansion synonymes/acronymes juridiques.
      → `FR-030`
- [ ] **T056** Parent-document : récupérer l'article complet des hits.
      → `FR-032`
- [ ] **T057** Tests : RRF, déduplication, filtres, seuil, absence de HyDE.
      → `FR-033`
- [ ] **T058** Budget de latence par étape + bascule automatique en requête unique si
      dépassement.
      → `FR-057`

## Phase P4 — Génération

- [ ] **T060** `generation/llm_client.py` : adaptateur OpenAI-compatible + streaming.
      → `FR-042`, `FR-040`
- [ ] **T061** `prompts/answer.jinja` : ancrage strict, citations, disclaimer, ton.
      → `FR-034`, `FR-035`, `FR-036`, `FR-039`
- [ ] **T062** `prompts/query_variants.jinja` et `prompts/rewrite.jinja`.
      → `FR-024`, `FR-037`
- [ ] **T063** `generation/prompt_builder.py` : injecter sources + métadonnées.
      → `FR-034`
- [ ] **T064** `generation/citation_checker.py` : vérifier chaque citation dans l'index.
      → `FR-038`
- [ ] **T065** `rag/pipeline.py` : orchestration reformulation → retrieval → génération
      → vérification → réponse.
      → `FR-035`
- [ ] **T066** Politique de refus explicite (sources insuffisantes / hors corpus).
      → `FR-041`
- [ ] **T067** Tests : refus, citations valides, multi-tours, streaming (LLM mocké).
- [ ] **T068** Défense prompt injection : contexte délimité, consignes prioritaires,
      taille d'entrée bornée + tests d'injection.
      → `FR-056`, `NFR-015`
- [ ] **T069** Chaîne de repli LLM (Groq → OpenAI → Ollama) + timeouts.
      → `FR-058`

## Phase P5 — API

- [ ] **T070** `api/app.py` : FastAPI, `/api/v1`, CORS restreint, middleware rate limit.
      → `FR-043`, `FR-045`, `FR-046`
- [ ] **T071** `api/routes/query.py` : POST `/query`, SSE + JSON.
      → `FR-040`, `FR-043`
- [ ] **T072** `api/routes/health.py`, `codes.py`.
      → `FR-043`
- [ ] **T073** `api/routes/ingest.py` + `eval.py` protégés par `X-Admin-Key`.
      → `FR-044`
- [ ] **T074** `api/routes/feedback.py`.
      → `FR-053`
- [ ] **T075** Schémas Pydantic alignés sur `contracts/openapi.yaml`.
      → `FR-043`
- [ ] **T076** Tests de contrat (validation contre OpenAPI) + tests d'intégration.

## Phase P6 — Frontend

- [ ] **T080** Initialiser Next.js (TypeScript, App Router).
- [ ] **T081** Client API + streaming SSE.
      → `FR-047`
- [ ] **T082** Écran chat multi-tours + nouvelle conversation.
      → `FR-047`
- [ ] **T083** Panneau filtres codes via `/api/v1/codes`.
      → `FR-043`, `FR-047`
- [ ] **T084** Panneau sources : article, code, page, lien PDF, extraits, statut projet.
      → `FR-047`
- [ ] **T085** Historique, export Markdown/PDF, feedback 👍/👎.
      → `FR-047`, `FR-053`
- [ ] **T086** Responsive mobile + accessibilité de base.
      → `NFR-010`
- [ ] **T087** Tests front (composants clés, parcours chat).

## Phase P7 — Évaluation

- [ ] **T090** Constituer `evaluation/dataset.jsonl` (30-50 questions, réponses de
      référence, articles attendus).
      → `FR-049`
- [ ] **T091** `evaluation/retrieval_eval.py` : Hit@k, MRR, NDCG@k.
      → `FR-050`
- [ ] **T092** `evaluation/answer_eval.py` : RAGAS (fidélité, pertinence, citations).
      → `FR-051`
- [ ] **T093** `scripts/run_eval.py` : latence p50/p95, coût, rapport horodaté.
      → `FR-052`
- [ ] **T094** Seuils de réussite : Hit@5 ≥ 0.90, citations ≥ 95 %, fidélité ≥ 0.90.
      → `NFR-011`, `NFR-012`
- [ ] **T095** Comparer bge-m3 vs e5-large et ajuster les paramètres.

## Phase P8 — Déploiement & sécurité

- [ ] **T100** `Dockerfile` API + `frontend/Dockerfile`.
- [ ] **T101** `docker-compose.yml` : api, frontend, qdrant, postgres, volumes,
      healthchecks, `restart: unless-stopped`.
      → `NFR-005`
- [ ] **T108** Reverse proxy TLS (Caddy/Nginx) + domaine + certificats.
      → `NFR-003`
- [ ] **T102** Logs JSON structurés + intégration Langfuse.
      → `NFR-007`
- [ ] **T103** Anonymisation des logs + purge à 90 jours.
      → `NFR-004`
- [ ] **T104** Scripts de sauvegarde (index + données + config).
- [ ] **T105** Documenter le déploiement VPS et la rotation des secrets.
      → `NFR-003`
- [ ] **T106** Vérifier les droits de rediffusion des PDF avant prod publique.
- [ ] **T107** Révoquer les clés API exposées et confirmer leur absence dans Git.

## Phase P9 — Optionnel (post-MVP)

- [ ] **T110** Activer le reranker (Cohere / bge-reranker-v2-m3), flux 20 → 5.
- [ ] **T111** CI GitHub Actions (tests + lint + éval).
- [ ] **T112** HyDE si le rappel reste insuffisant.
- [ ] **T113** Support Wolof / Anglais.
- [ ] **T114** Upload de documents par les administrateurs.

## Définition de « terminé »

Une tâche est terminée lorsque : code mergé, tests passants, exigences liées couvertes,
documentation mise à jour, et évaluation non régressée pour les tâches qui l'exigent.
