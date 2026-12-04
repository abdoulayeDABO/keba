# Kebaa — Développement

## Prérequis

- Python 3.12
- `pip`
- Git
- (Optionnel) Docker, pour reproduire l'environnement de déploiement
- (Optionnel) [Ollama](https://ollama.com/) pour le LLM local
- (Optionnel) `poppler-utils` pour le script d'audit `pdftotext`
- (Phase ultérieure) Node.js 20+ pour le frontend Next.js

## Installation locale

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Renseigner les secrets dans `.env`. Les paramètres non sensibles restent dans
`config/llm_config.yaml` et `config/retriever_config.yaml`.

## Configuration

Le profil est sélectionné par `APP_ENV` :

```bash
export APP_ENV=local    # Ollama + Chroma + bge-m3
export APP_ENV=staging  # Groq/OpenAI + Qdrant
export APP_ENV=prod     # Groq/OpenAI + Qdrant
```

Les YAML contiennent des sections `defaults` et `profiles` fusionnées au chargement.
Les secrets ne sont jamais écrits dans les YAML : les fichiers indiquent seulement le nom
de la variable à lire (`api_key_env`, `dsn_env`, etc.).

### Variables d'environnement

| Variable | Rôle |
|---|---|
| `APP_ENV` | Profil actif : `local`, `staging`, `prod` |
| `OLLAMA_API_KEY` | Clé Ollama (valeur libre en local) |
| `GROQ_API_KEY` | Clé Groq |
| `OPENAI_API_KEY` | Clé OpenAI (LLM et embeddings cloud) |
| `EMBEDDINGS_PROVIDER` | `fastembed` ou `openai` |
| `EMBEDDINGS_MODEL` | Modèle d'embedding, ex. `BAAI/bge-m3` |
| `VECTOR_STORE` | `chroma` ou `qdrant` |
| `CHROMA_PATH` | Chemin local de Chroma |
| `QDRANT_URL` | URL du service Qdrant |
| `QDRANT_API_KEY` | Clé Qdrant |
| `COHERE_API_KEY` | Reranking Cohere (optionnel) |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | Observabilité Langfuse |
| `ADMIN_API_KEY` | Endpoints d'administration (`X-Admin-Key`) |
| `CORS_ORIGINS` | Origines autorisées, séparées par des virgules |

## Structure du projet

```
kebaa/
├── config/              # llm_config.yaml, retriever_config.yaml
├── data/                # raw (PDF non versionnés), processed, vectordb
├── src/
│   ├── ingestion/       # loader.py, cleaner.py, state.py
│   ├── chunking/        # chunker.py, overlap_manager.py, metadata_tagger.py
│   ├── embedding/       # local_embedder.py, openai_embedder.py, cache
│   ├── indexing/        # chroma_store.py, qdrant_store.py, bm25_index.py
│   ├── retrieval/       # dense, BM25, RAG Fusion, variantes
│   ├── reranking/       # base_reranker.py, cohere_reranker.py
│   ├── generation/      # llm_client.py, prompt_builder.py, citations
│   ├── rag/             # pipeline.py (orchestration de bout en bout)
│   └── api/             # app.py, routes/, schémas Pydantic
├── prompts/             # answer.jinja, query_variants.jinja, rewrite.jinja
├── evaluation/          # retrieval_eval.py, answer_eval.py
├── scripts/             # build_index.py, run_eval.py, ingest_documents.sh
├── specs/               # spécifications et audits
├── Dockerfile
├── Makefile
└── requirements.txt
```

Les modules s'importent avec `src` dans `PYTHONPATH` :

```bash
export PYTHONPATH=src
```

## Données et ingestion

Les PDF ne sont **pas versionnés**. Seul `data/raw/sources.txt` contient les URLs
d'origine. Télécharger les PDF listés puis les placer dans `data/raw/`.

Construire les chunks :

```bash
PYTHONPATH=src python scripts/build_index.py --env local
```

Ou via le script d'ingestion :

```bash
bash scripts/ingest_documents.sh --env local
```

Le pipeline extrait le texte avec PyMuPDF et bascule automatiquement sur `pdftotext`
si PyMuPDF n'est pas installé. Forcer un moteur :

```bash
PYTHONPATH=src python scripts/build_index.py --engine pdftotext
```

Les chunks sont écrits dans `data/processed/<code>.jsonl` et `.md` ; les sommaires sont
conservés séparément dans `<code>.toc.md`. Le découpage cible 700 tokens avec 80 de
chevauchement (tiktoken si disponible, sinon approximation).

L'ingestion est incrémentale : `data/processed/ingestion_state.json` mémorise le SHA-256
de chaque document. Utiliser `--force` pour réingérer un document inchangé.

Construire l'index BM25 local (sans téléchargement de modèle) :

```bash
make bm25
# ou
PYTHONPATH=src python scripts/build_index.py --bm25
```

Construire les embeddings et l'index vectoriel (Chroma par défaut) :

```bash
make vectors
# équivalent à
PYTHONPATH=src python scripts/build_index.py --embed --store chroma --bm25
```

Pour Qdrant :

```bash
PYTHONPATH=src python scripts/build_index.py --embed --store qdrant --bm25
```

Le manifeste `data/processed/index_manifest.json` contient le modèle, la dimension, le
hash du corpus, la version du chunker et les paramètres d'index. Les collections sont
versionnées par modèle (`kebaa_<modele>_<version>`), donc changer de modèle impose une
nouvelle version de collection.

## Tests et qualité

```bash
make test
make lint
make format
```

Équivalents directs :

```bash
PYTHONPATH=src python -m pytest
ruff check .
mypy --ignore-missing-imports src evaluation
```

Les tests couvrent le nettoyage, la détection d'articles, le chunking, les métriques et
un contrôle golden du corpus local (ignoré si les PDF sont absents).

## Pre-commit

```bash
pre-commit install
pre-commit run --all-files
```

Les hooks configurent `ruff`, `mypy`, `gitleaks` et `yamllint`. Aucun secret ne doit
être commité.

## API

Lancer l'API FastAPI :

```bash
export ADMIN_API_KEY=dev-secret
PYTHONPATH=src uvicorn api.app:app --reload --port 8000
```

Endpoints principaux :

- `GET /api/v1/health`
- `GET /api/v1/codes`
- `POST /api/v1/query` (JSON ou `Accept: text/event-stream` pour le SSE)
- `POST /api/v1/feedback`
- `POST /api/v1/ingest` et `POST /api/v1/eval` (en-tête `X-Admin-Key`)

La documentation interactive est disponible sur `http://localhost:8000/docs`.
Le frontend Next.js sera lancé séparément avec `npm run dev` et pointera vers
`NEXT_PUBLIC_API_URL`.

## Dépannage

- **PyMuPDF manquant** : `pip install pymupdf`.
- **Téléchargement de modèle lent** : le premier lancement de `fastembed` télécharge
  `BAAI/bge-m3` ; prévoir de la place et une connexion stable.
- **Ollama indisponible** : vérifier `http://localhost:11434` et le modèle
  (`ollama pull llama3.1:8b`).
- **Import `ingestion` introuvable** : vérifier `PYTHONPATH=src` ou utiliser le `Makefile`.
