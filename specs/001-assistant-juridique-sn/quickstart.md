# Quickstart — Kebaa

> ⚠️ Ce guide décrit les commandes **cibles**. L'implémentation n'est pas encore
> réalisée ; voir `tasks.md` pour l'ordre de construction.

## Prérequis

- Python 3.12
- Node.js 20+ (frontend Next.js, phase ultérieure)
- Docker + Docker Compose (production / Qdrant, phase ultérieure)
- (Optionnel) [Ollama](https://ollama.com/) pour le LLM local
- (Optionnel) Clé Groq / OpenAI pour le cloud

## 1. Installation locale

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# renseigner les clés dans .env
```

## 2. Configuration

```bash
# Profil local (Chroma + bge-m3 + Ollama)
export APP_ENV=local

# Profil production (Qdrant + text-embedding-3-large + Groq)
export APP_ENV=prod
```

Les paramètres sont dans `config/*.yaml` ; les secrets dans `.env`.

## 3. Ingestion du corpus

```bash
# Télécharger le modèle d'embedding local au premier lancement
PYTHONPATH=src python scripts/build_index.py --env local

# Ou via le script complet
./scripts/ingest_documents.sh
```

Résultat attendu :

```
data/processed/codedutravail.jsonl
data/processed/codedutravail.md
...
data/vectordb/chroma/            # index local
```

## 4. Lancer l'API (phase P5, non implémentée)

```bash
PYTHONPATH=src uvicorn src.api.app:app --reload --port 8000
```

- Swagger : http://localhost:8000/docs
- Health : http://localhost:8000/api/v1/health
- Codes : http://localhost:8000/api/v1/codes

## 5. Poser une question

```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -d '{"question":"Quelle est la durée légale du travail au Sénégal ?","codes":["code-du-travail"]}'
```

En streaming :

```bash
curl -N -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -d '{"question":"Quelle est la durée légale du travail au Sénégal ?"}'
```

## 6. Frontend

```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Ouvrir http://localhost:3000.

## 7. Évaluation

```bash
PYTHONPATH=src python scripts/run_eval.py --dataset evaluation/dataset.jsonl
```

Affiche Hit@k, MRR, NDCG@k, fidélité, pertinence, exactitude des citations, latence.

## 8. Production (Docker Compose)

```bash
cp .env.example .env
docker compose up -d --build
```

Services :

| Service | Port | Rôle |
|---|---|---|
| `api` | 8000 | FastAPI |
| `frontend` | 3000 | Next.js |
| `qdrant` | 6333 | Base vectorielle |

## 9. Ingestion en production

```bash
curl -X POST https://api.example.sn/api/v1/ingest \
  -H "X-Admin-Key: $ADMIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"force": false}'
```

## 10. Dépannage

| Problème | Piste |
|---|---|
| Modèle bge-m3 introuvable | Vérifier la connexion et `fastembed` |
| Réponses sans source | Vérifier l'index et le seuil de pertinence |
| Latence élevée | Réduire `n_variants`, utiliser un petit modèle |
| Erreur Qdrant | Vérifier `QDRANT_URL` et le conteneur |
| Clé admin refusée | Vérifier `ADMIN_API_KEY` dans `.env` |
