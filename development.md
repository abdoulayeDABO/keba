# Keba — Guide de développement

Ce guide décrit l'installation locale, la configuration, les commandes de développement,
les tests et le dépannage.

---

## Prérequis

| Outil | Version | Obligatoire |
|---|---|---|
| Python | 3.12 | Oui |
| pip | récent | Oui |
| Git | — | Oui |
| Node.js | 20+ | Oui (frontend) |
| npm | 10+ | Oui (frontend) |
| Ollama | — | Recommandé en local |
| `poppler-utils` | — | Optionnel (`pdftotext`) |
| Docker + Compose | 24+ | Recommandé |

---

## 0. Docker (recette / développement)

```bash
docker compose up --build

# logs, arrêt et reconstruction
docker compose logs -f api web
docker compose down
```

- `compose.override.yml` est chargé automatiquement par `docker compose up`.
- En production : `docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod up -d --build`.
- API : <http://localhost:8000/docs> · Frontend : <http://localhost:3000>
- Le code est monté en volume : hot reload côté FastAPI et Next.js.
- Profil `APP_ENV=test` (défini dans `.env`), Ollama sur `host.docker.internal:11434`.

---

## 1. Backend

### Installation

Depuis la racine du projet :

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Renseigner les secrets dans `.env` (local) ou `.env.prod` (serveur). Les paramètres
non sensibles restent dans `config/llm_config.yaml` et `config/retriever_config.yaml`.

Les modules Python s'importent via `PYTHONPATH=src` :

```bash
export PYTHONPATH=src
```

### Configuration

Le profil est sélectionné par `APP_ENV` (`test` ou `prod`) :

```bash
export APP_ENV=test     # Ollama (modèle léger) + embeddings fastembed
export APP_ENV=prod     # cloud ou auto-hébergé, selon les variables LLM_* / EMBEDDINGS_*
```

En production, le fournisseur d'inférence et celui des embeddings se choisissent
indépendamment (auto-hébergé, cloud ou mixte) via `.env.prod` :
`LLM_BASE_URL`, `LLM_MODEL`, `LLM_SMALL_MODEL`, `LLM_API_KEY_ENV`, `EMBEDDINGS_PROVIDER`,
`EMBEDDINGS_MODEL`, `EMBEDDINGS_BASE_URL`. Changer de fournisseur d'embeddings impose
de reconstruire l'index.

Les fichiers YAML contiennent des sections `defaults` et `profiles` fusionnées au
chargement. Ils ne contiennent jamais de secrets : ils indiquent seulement le nom de la
variable d'environnement à lire (`api_key_env`).

| Variable | Rôle |
|---|---|
| `APP_ENV` | Profil actif : `test` ou `prod` |
| `LLM_BASE_URL` / `LLM_MODEL` | Surcharge du fournisseur d'inférence |
| `OLLAMA_API_KEY` | Clé Ollama (valeur libre en local) |
| `GROQ_API_KEY` | Clé Groq |
| `OPENAI_API_KEY` | Clé OpenAI (cloud) |
| `EMBEDDINGS_PROVIDER` | `fastembed` (auto-hébergé) ou `openai` (cloud) |
| `EMBEDDINGS_MODEL` | Modèle d'embedding, ex. `paraphrase-multilingual-MiniLM-L12-v2` |
| `VECTOR_STORE` | `chroma` ou `qdrant` |
| `CHROMA_PATH` | Chemin local de Chroma |
| `QDRANT_URL` / `QDRANT_API_KEY` | Connexion Qdrant |
| `COHERE_API_KEY` | Reranking Cohere (optionnel) |
| `ADMIN_API_KEY` | Endpoints d'administration (`X-Admin-Key`) |
| `CORS_ORIGINS` | Origines autorisées, séparées par des virgules |

### Lancer l'API

```bash
make serve
# ou
export ADMIN_API_KEY=dev-secret
PYTHONPATH=src uvicorn api.app:app --reload --port 8000
```

- API : <http://localhost:8000>
- Swagger : <http://localhost:8000/docs>
- Santé : <http://localhost:8000/api/v1/health>

Le pipeline RAG est construit à la première requête :
BM25 + génération LangChain (`ChatOpenAI`). Le premier appel charge l'index, prévoir
quelques secondes de latence supplémentaire.

### Modèle local (Ollama)

Le profil `test` utilise Ollama. Vérifier que le service tourne et que le modèle est
disponible :

```bash
ollama serve
ollama pull llama3.2:1b
```

Pour utiliser un autre modèle, surcharger par variable d'environnement (sans éditer le
YAML) :

```bash
export LLM_MODEL=qwen2.5:1.5b-instruct
export LLM_SMALL_MODEL=qwen2.5:1.5b-instruct
```

---

## 2. Données et indexation

Les PDF ne sont **pas versionnés**. Seul `data/raw/sources.txt` contient les URLs
d'origine. Télécharger les PDF listés, puis les placer dans `data/raw/`.

### Construire les chunks

```bash
PYTHONPATH=src python scripts/build_index.py --env test
bash scripts/ingest_documents.sh --env test                  # variante
PYTHONPATH=src python scripts/build_index.py --engine pdftotext
```

Le pipeline extrait le texte avec PyMuPDF et bascule automatiquement sur `pdftotext` si
PyMuPDF n'est pas disponible ; la dernière commande force ce moteur.

Sorties :

- `data/processed/<code>.jsonl` (format unique des chunks)
- `data/processed/ingestion_state.json` pour l'état incrémental

Le découpage cible 700 tokens avec 80 de chevauchement (tiktoken si disponible).

L'ingestion est incrémentale : le SHA-256 de chaque document est mémorisé. Utiliser
`--force` pour réingérer un document inchangé.

### Construire l'index BM25

```bash
make bm25
# ou
PYTHONPATH=src python scripts/build_index.py --bm25
```

L'index est écrit dans `data/processed/bm25.json`. C'est l'index utilisé par le pipeline
de l'API.

### Construire les embeddings et lancer la recherche dense

Le mode de retrieval est choisi par `RETRIEVAL_MODE` :

| Valeur | Comportement |
|---|---|
| `dense` (défaut) | Recherche sémantique seule (Chroma), repli BM25 sans index |
| `auto` | Dense si l'index vectoriel existe, sinon BM25 |
| `bm25` | Recherche lexicale seule |
| `hybrid` | Dense + BM25 fusionnés par RRF (optionnel) |

#### 1. Construire l'index vectoriel

```bash
make vectors
PYTHONPATH=src python scripts/build_index.py --embed --store chroma --bm25
PYTHONPATH=src python scripts/build_index.py --embed --store qdrant --bm25
PYTHONPATH=src python scripts/build_index.py --embed --store chroma --bm25 \
  --embedding-model text-embedding-3-large
```

Le premier `make vectors` télécharge le modèle d'embedding local léger
(`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, 384 dims, ~0,22 Go) via
`fastembed`. Ce modèle limite fortement la mémoire et le temps de démarrage par rapport à
`multilingual-e5-large` (2,24 Go) ; la dernière commande du bloc ci-dessus bascule sur les
embeddings OpenAI.

Le manifeste `data/processed/index_manifest.json` décrit le modèle, la dimension, le hash
du corpus, la version du chunker et les paramètres d'index. Les collections sont
versionnées par modèle : `keba_<modele>_<version>`.

#### 2. Lancer l'API en dense (par défaut)

```bash
make serve
# ou
RETRIEVAL_MODE=dense PYTHONPATH=src uvicorn api.app:app --reload --port 8000
# ou de façon persistante dans .env : RETRIEVAL_MODE=dense
```

Avec `RETRIEVAL_MODE=auto`, il suffit d'avoir construit `data/vectordb/chroma` et
`data/processed/index_manifest.json` : l'API bascule automatiquement en dense au
prochain démarrage. L'hybride reste disponible avec `make serve-hybrid` ou
`RETRIEVAL_MODE=hybrid`.

Vérifier le mode effectif :

```bash
curl -s http://localhost:8000/api/v1/health
```

> Le mode est aussi exposé par le pipeline (`pipeline.retrieval_mode`). Si l'index
> vectoriel est absent alors que `RETRIEVAL_MODE=hybrid` est demandé, l'API renvoie une
> erreur claire invitant à lancer `make vectors`.

---

## 3. Frontend

Le frontend Next.js (App Router, TypeScript) vit dans `frontend/`.

### Installation et lancement

```bash
cd frontend
npm install
npm run dev                  # http://localhost:3000
```

En Docker, le service `web` reçoit le `.env` racine. En local, créer
`frontend/.env.local` avec les variables de la section Frontend de `.env.example`
(`API_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SITE_URL`,
`GOOGLE_GENERATIVE_AI_API_KEY`, `CHAT_MODEL`).

### Vérifications

```bash
npm run typecheck
npm run build
```

### Structure

```text
frontend/
├── app/                       # pages, layout, styles globaux
├── components/
│   ├── ui/                    # composants shadcn/ui
│   └── ai-elements/           # Prompt Input, Suggestion
└── lib/                       # chat, RAG, sources, suggestions, feedback
```

Le chat passe par la route Next.js `/api/chat`, qui proxifie `/api/v1/query` en SSE
vers le backend RAG ; le feedback est affiché sous chaque réponse et envoie
`POST /api/v1/feedback` à l'API FastAPI avec l'`answer_id` et la note `up`/`down`,
via des icônes lucide (sans emoji).

---

## 4. Tests et qualité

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

Les tests couvrent le nettoyage, la détection d'articles, le chunking, le retrieval, le
pipeline RAG, l'API et les métriques. Un contrôle golden du corpus local est ignoré si
les PDF sont absents.

### Pre-commit

```bash
pre-commit install
pre-commit run --all-files
```

Les hooks configurent `ruff`, `mypy`, `gitleaks` et `yamllint`. Aucun secret ne doit être
commité.

---

## 5. Évaluation

Le jeu `evaluation/dataset.jsonl` contient 100 questions synthétiques générées par LLM,
chacune associée aux `chunk_id` attendus.

```bash
# Retrieval : BM25, hybride ou résultats précalculés
PYTHONPATH=src python scripts/run_eval.py --retriever bm25
PYTHONPATH=src python scripts/run_eval.py --retriever hybrid --store chroma
PYTHONPATH=src python scripts/run_eval.py --retriever precomputed

# Génération : citations, gold cité, refus, puis fidélité avec un juge plus fort
PYTHONPATH=src python scripts/run_generation_eval.py
PYTHONPATH=src python scripts/run_generation_eval.py --judge --judge-model <modele-pro>
```

Chaque exécution écrit un rapport JSON + Markdown horodaté dans `evaluation/reports/`
(ignoré par Git). Seuils cibles : Hit@5 ≥ 0,90 et couverture des citations ≥ 0,95.

---

## 6. Dépannage

| Problème | Solution |
|---|---|
| `ModuleNotFoundError: ingestion` | Vérifier `PYTHONPATH=src` ou utiliser `make`. |
| `Index BM25 introuvable` | Lancer `make bm25`. |
| Ollama ne répond pas | Vérifier `http://localhost:11434`, lancer `ollama serve`. |
| Modèle Ollama absent | `ollama pull llama3.2:1b` ou adapter `config/llm_config.yaml`. |
| Réponse très lente en local | Le CPU est lent ; utiliser un modèle plus petit ou un fournisseur cloud. |
| PyMuPDF manquant | `pip install pymupdf`. |
| Téléchargement `fastembed` lent | Le premier lancement télécharge `paraphrase-multilingual-MiniLM-L12-v2`. |
| Erreur CORS | Ajouter l'URL du frontend dans `CORS_ORIGINS`. |
