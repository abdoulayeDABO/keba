# Plan d'implémentation — Kebaa

> Projet : `001-assistant-juridique-sn`
> Basé sur : `spec.md` v0.1.0 et `.specify/memory/constitution.md` v1.0.0
> Statut : à valider avant tout code

## 1. Résumé technique

Pipeline RAG modulaire et agnostique du fournisseur :

- **Ingestion** : PDF → PyMuPDF → nettoyage → découpage par article → JSONL/Markdown.
- **Indexation** : embeddings (local ou cloud) + BM25 → Chroma (local) / Qdrant (prod).
- **Retrieval** : RAG Fusion (4 variantes) → dense + BM25 → RRF (k=60, 0.6/0.4).
- **Génération** : LLM (Ollama/Groq/OpenAI/Mistral/Anthropic/Azure) → réponse citée.
- **API** : FastAPI (`/api/v1`) + streaming SSE.
- **Frontend** : React/Next.js.
- **Évaluation** : RAGAS + métriques de retrieval.
- **Déploiement** : Docker Compose sur VPS.

## 2. Stack retenue

| Couche | Choix | Rôle |
|---|---|---|
| Runtime | Python 3.12, `uv` | Exécution et dépendances |
| Extraction PDF | PyMuPDF (`fitz`) | Ordre de lecture multi-colonnes |
| Embeddings locaux | fastembed, `BAAI/bge-m3` | Gratuit, multilingue, 1024 dims |
| Embeddings cloud | `text-embedding-3-large` | Qualité max en prod |
| LLM | API OpenAI-compatible | Ollama, Groq, OpenAI, Mistral, Azure |
| Vector store local | Chroma | Persistance disque, zéro infra |
| Vector store prod | Qdrant | Scalabilité, sparse vectors BM25 |
| BM25 local | `rank_bm25` | Recherche lexicale |
| BM25 prod | Qdrant sparse | Recherche lexicale scalable |
| Reranker | Interface seule (désactivée) | Activation future Cohere/local |
| API | FastAPI + Uvicorn | REST + SSE |
| Frontend | Next.js (React) | Chat, filtres, sources |
| Éval | RAGAS | Fidélité, pertinence, citations |
| Observabilité | logs structurés + Langfuse | Traçage et qualité |
| Persistance (différée) | SQLite local / Postgres prod | Conversations, feedback, ingestion, éval — ajout ultérieur |
| Conteneurs (différé) | Docker Compose | API + front + Qdrant + Postgres — ajout ultérieur |

## 3. Architecture des composants

```
                       ┌─────────────────────────────┐
                       │  Frontend Next.js (chat)    │
                       └──────────────┬──────────────┘
                                      │ HTTP / SSE
                       ┌──────────────▼──────────────┐
                       │  FastAPI /api/v1            │
                       │  query | codes | health     │
                       │  ingest | feedback | eval   │
                       └──────┬───────────┬──────────┘
                              │           │
              ┌───────────────▼──┐   ┌────▼─────────────────┐
              │  RAG Service     │   │  Ingestion Service   │
              │  - query rewrite │   │  - loader (PyMuPDF)  │
              │  - RAG Fusion    │   │  - splitter/chunker  │
              │  - generation    │   │  - metadata tagger   │
              └───┬─────────┬────┘   └────┬─────────────────┘
                  │         │             │
        ┌─────────▼──┐  ┌───▼──────┐  ┌───▼──────────────┐
        │ Retriever  │  │ LLM      │  │ Embedding        │
        │ dense+BM25 │  │ Adapter  │  │ Adapter + cache  │
        │ + RRF      │  │ (config) │  │ (local/cloud)    │
        └─────┬──────┘  └──────────┘  └───┬──────────────┘
              │                           │
        ┌─────▼───────────────────────────▼──────┐
        │  VectorStore Adapter (Chroma/Qdrant)    │
        │  + index BM25                           │
        └─────────────────────────────────────────┘
```

## 4. Arborescence cible

Arborescence de référence du projet. La couche API/front et la persistance relationnelle
sont prévues en phases ultérieures, hors périmètre de cette arborescence initiale.

```
kebaa/
├── config/
│   ├── llm_config.yaml          # modèle LLM, température, max_tokens
│   └── retriever_config.yaml    # top_k, poids hybride, seuils
├── data/
│   ├── raw/                     # PDF + sources.txt
│   ├── processed/               # JSONL + Markdown nettoyés
│   └── vectordb/                # index Chroma local
├── src/
│   ├── ingestion/
│   │   ├── loader.py            # PDF, texte
│   │   └── splitter.py          # découpe brute
│   ├── chunking/
│   │   ├── chunker.py           # 1 chunk = 1 article
│   │   ├── overlap_manager.py   # chevauchement
│   │   └── metadata_tagger.py   # code, livre, titre, article, page
│   ├── embedding/
│   │   ├── base_embedder.py     # interface commune
│   │   ├── openai_embedder.py   # API compatible (bge-m3 / e5)
│   │   └── embedding_cache.py   # cache SQLite
│   ├── retrieval/
│   │   ├── retriever.py         # similarité dense
│   │   └── hybrid_retriever.py  # BM25 + dense, fusion RRF
│   ├── reranking/
│   │   ├── base_reranker.py     # interface (désactivée v1)
│   │   └── cohere_reranker.py   # activation future
│   └── generation/
│       ├── prompt_builder.py    # Jinja + sources
│       └── llm_client.py        # adaptateur LLM
├── evaluation/
│   ├── retrieval_eval.py        # Hit@k, MRR, NDCG@k
│   └── answer_eval.py           # RAGAS
├── scripts/
│   ├── ingest_documents.sh
│   ├── build_index.py
│   ├── run_eval.py
│   └── spike_data_audit.py      # audit qualité du corpus (spike)
├── specs/
├── .env.example
├── .gitignore
├── Dockerfile
├── requirements.txt
└── README.md
```

## 5. Configuration

### 5.1 Principe

- `config/*.yaml` : paramètres non sensibles, versionnés.
- `.env` : secrets uniquement (clés API), jamais commité.
- `APP_ENV=local|staging|prod` sélectionne le profil et bascule LLM + embeddings + store.

### 5.2 `config/llm_config.yaml` (extrait)

```yaml
defaults:
  temperature: 0
  max_tokens: 1200
  timeout_s: 60
  max_retries: 3

profiles:
  local:
    provider: openai_compatible
    base_url: http://localhost:11434/v1
    model: llama3.1:8b
    api_key_env: OLLAMA_API_KEY
  prod:
    provider: openai_compatible
    base_url: https://api.groq.com/openai/v1
    model: llama-3.3-70b-versatile
    api_key_env: GROQ_API_KEY
```

### 5.3 `config/retriever_config.yaml` (extrait)

```yaml
rag_fusion:
  enabled: true
  n_variants: 4
  variant_model: small
dense:
  top_k: 5
bm25:
  top_k: 5
  language: fr
  stemmer: true
fusion:
  method: rrf
  k: 60
  weights:
    dense: 0.6
    bm25: 0.4
final:
  top_n: 10
  min_score: 0.25
  deduplicate: true
  parent_document: true
rerank:
  enabled: false
  top_n_before: 20
  top_n_after: 5
```

## 6. Flux de données

### 6.1 Ingestion

1. Scanner `data/raw`, calculer le hash de chaque fichier.
2. Ignorer les fichiers inchangés (cache d'ingestion).
3. Extraire le texte page par page avec PyMuPDF.
4. Nettoyer le texte et détecter les frontières d'articles.
5. Construire les chunks article/alinéa + métadonnées + parent-child.
6. Écrire `data/processed/*.jsonl` et `*.md`.
7. Calculer les embeddings (avec cache) et l'index BM25.
8. Écrire dans Chroma (local) ou Qdrant (prod), index versionné par modèle.

### 6.2 Requête

1. Recevoir `question`, `codes[]`, `conversation_id`, `history`.
2. Reformuler la question avec l'historique (multi-tours).
3. Générer 4 variantes (petit LLM).
4. Pour chaque variante : top 5 dense + top 5 BM25.
5. Fusion RRF k=60, pondération 0.6/0.4, déduplication.
6. Appliquer seuil ; si insuffisant → refus.
7. Récupérer les articles parents des passages retenus.
8. Construire le prompt, appeler le LLM en streaming.
9. Vérifier les citations, ajouter l'avertissement, renvoyer en SSE.

## 7. API (résumé)

| Méthode | Chemin | Auth | Description |
|---|---|---|---|
| POST | `/api/v1/query` | non | Question → réponse SSE/JSON |
| GET | `/api/v1/health` | non | État du service |
| GET | `/api/v1/codes` | non | Liste des codes + métadonnées |
| POST | `/api/v1/ingest` | clé admin | Ingestion incrémentale |
| POST | `/api/v1/feedback` | non | 👍/👎 anonyme |
| POST | `/api/v1/eval` | clé admin | Lance l'évaluation |

Contrat détaillé : `contracts/openapi.yaml`.

## 8. Frontend

- Next.js (App Router), TypeScript.
- Écran chat multi-tours avec streaming SSE.
- Panneau de filtres (codes), panneau sources (article, page, lien PDF).
- Historique local, export Markdown/PDF, feedback 👍/👎.
- Responsive mobile, textes en français.
- Variables : `NEXT_PUBLIC_API_URL`.

## 9. Sécurité

- Secrets via `.env` local et GitHub Secrets ; `.env` dans `.gitignore`.
- Clé admin pour `/ingest` et `/eval` (`X-Admin-Key`).
- Rate limit par IP (middleware).
- CORS restreint (localhost + domaine prod).
- Logs anonymisés, rétention 90 jours.
- Vérification des droits de rediffusion avant prod publique.
- **Prompt injection** : contexte délimité comme donnée non fiable, consignes système
  prioritaires, taille d'entrée bornée.
- **Chaîne de repli LLM** (Groq → OpenAI → Ollama) et timeouts par étape.
- **Budget de latence** : si la génération des variantes dépasse le budget, basculer en
  requête unique.
- **Manifeste d'index** versionné pour garantir la reproductibilité.
- Pre-commit local : `ruff`, `mypy`, `gitleaks`, `yamllint` (pas de CI pour l'instant).

### 9.1 Déploiement

- Reverse proxy TLS (Caddy ou Nginx) devant l'API et le front.
- Healthchecks Docker + `restart: unless-stopped`.
- Sauvegardes testées : Postgres, index Qdrant, `data/processed`, `config`.
- Rotation documentée des secrets (`X-Admin-Key`, clés LLM, Langfuse).

## 10. Observabilité

- Logs JSON structurés (requête, latence, modèle, nb passages, refus).
- Langfuse : trace des appels LLM, prompts, coûts.
- Métriques d'évaluation horodatées.

## 11. Phases de livraison

| Phase | Contenu | Sortie vérifiable |
|---|---|---|
| P0 — Setup | requirements.txt, config YAML, .env.example, Makefile | `pip install -r requirements.txt`, config chargée |
| P1 — Ingestion | loader, cleaner, chunker, metadata | JSONL/MD pour les 6 codes |
| P2 — Index | embeddings, cache, Chroma/Qdrant, BM25 | index interrogeable |
| P3 — Retrieval | RAG Fusion, RRF, filtres, seuil | top-n pertinent |
| P4 — Génération | prompt, LLM, citations, refus, streaming | réponses sourcées |
| P5 — API | FastAPI, endpoints, SSE, admin key | contrat respecté |
| P6 — Front | Next.js chat + sources + filtres | parcours complet |
| P7 — Éval | dataset, RAGAS, métriques | rapport reproductible |
| P8 — Deploy | Docker Compose, VPS, Langfuse | service en ligne |

**Spike data réalisé** (voir `data-quality-report.md`) : 3 230 titres d'articles,
3 229 uniques, COCC 196 variantes `AU/DCG`, OHADA `Article 86` dupliqué, pagination
imprimée = pagination PDF sur ce corpus. À rejouer avec PyMuPDF pour valider
l'extraction définitive.

## 12. Stratégie de tests

- **Unitaires** : nettoyage, détection d'articles, chunking, fusion RRF, cache.
- **Intégration** : ingestion d'un PDF fixture → index → requête → réponse (LLM mocké).
- **Contrat** : validation des réponses FastAPI contre `openapi.yaml`.
- **Évaluation** : jeu de 30-50 questions, seuils NFR-011/012.
- **Non-régression** : snapshots des chunks sur les 6 codes.

## 13. Décisions clés

| ID | Décision | Justification |
|---|---|---|
| D-01 | PyMuPDF | Ordre de lecture correct sur PDF 2 colonnes |
| D-02 | 1 chunk = 1 article + parent-child | Précision + complétude juridique |
| D-03 | bge-m3 local | Multilingue, gratuit, robuste |
| D-04 | RAG Fusion + RRF | Meilleur rappel sur questions vagues |
| D-05 | Hybride dense + BM25 | Sémantique + exactitude des termes |
| D-06 | Reranker désactivé v1 | Simplicité, activable ensuite |
| D-07 | Chroma local / Qdrant prod | Zéro infra en dev, scalable en prod |
| D-08 | API OpenAI-compatible | Un adaptateur couvre la majorité des fournisseurs |
| D-09 | SSE | Streaming simple et compatible navigateur |
| D-10 | RAGAS | Standard d'évaluation RAG |

## 14. Risques d'implémentation

- **Détection d'articles hétérogène** entre codes → audit + tests de non-régression.
- **Qualité des embeddings locaux** → comparer bge-m3 vs e5-large sur le jeu d'éval.
- **Latence RAG Fusion** (4 variantes × 2 retrievers) → plafond 4, cache, petit modèle.
- **Coût cloud** → budget par requête, modèles économiques, monitoring Langfuse.
- **Droits documentaires** → vérification juridique avant prod.
