# Déploiement de Keba

Deux modes : **sans Docker** (processus Python/Node + reverse proxy) et **avec Docker Compose**
(dev local ou production avec Traefik). Pour le runbook serveur détaillé (secrets, sauvegardes,
mise à jour), voir [deployment.md](./deployment.md).

## Configuration commune

Un seul modèle : `.env.example`.

```bash
cp .env.example .env          # local / recette
cp .env.example .env.prod     # production
chmod 600 .env.prod
```

Variables clés : `APP_ENV` (`test`|`prod`), `LLM_*`, `EMBEDDINGS_*`, `RETRIEVAL_MODE`,
`ADMIN_API_KEY`, `CORS_ORIGINS`, `API_URL`, `NEXT_PUBLIC_*`.

Le frontend reçoit le `.env` racine via Compose. Hors Docker, créer `frontend/.env.local`
avec la section Frontend de `.env.example`.

---

## 1. Déploiement sans Docker

### Backend (FastAPI)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# Index BM25 + embeddings (obligatoire pour le retrieval hybride)
PYTHONPATH=src python scripts/build_index.py --bm25
PYTHONPATH=src python scripts/build_index.py --embed --store chroma --bm25

# API
APP_ENV=prod PYTHONPATH=src uvicorn api.app:app --host 0.0.0.0 --port 8000 --workers 2
```

### Frontend (Next.js)

```bash
cd frontend
npm ci
API_URL=http://127.0.0.1:8000 npm run build
API_URL=http://127.0.0.1:8000 npm run start   # port 3000
```

`API_URL` est utilisé par les routes serveur Next.js (`/api/chat`, `/api/suggestions`).
`NEXT_PUBLIC_*` sont figées au build.

### Reverse proxy

Exposer le frontend (3000) et router `/api/v1` vers FastAPI (8000). Exemple Traefik/Caddy/Nginx :
- `/api/v1/*` → `http://127.0.0.1:8000`
- `/*` → `http://127.0.0.1:3000`

Vérifications : `GET /api/v1/health`, `GET /docs`, page d'accueil.

---

## 2. Déploiement avec Docker Compose

### Structure

```text
compose.yml            # socle commun : api + web, réseau, volumes
compose.override.yml   # dev : ports 8000/3000, hot reload, Ollama hôte (auto-chargé)
compose.prod.yml       # prod : Traefik, restart, labels, sans ports api/web
```

### Développement (base + override)

```bash
cp .env.example .env
docker compose up --build
docker compose logs -f api web
docker compose down
```

`compose.override.yml` est fusionné automatiquement tant qu'on n'utilise pas `-f`.

### Production (base + prod, sans override)

```bash
cp .env.example .env.prod
chmod 600 .env.prod
# Renseigner KEBA_HOST, les clés et NEXT_PUBLIC_SITE_URL dans .env.prod

docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod up -d --build
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod ps
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod logs -f traefik api web
```

Avantage du fichier `-f` : `compose.override.yml` (ports de dev, montages source) **n'est pas**
chargé en production.

### Reconstruction des index

```bash
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod \
  run --rm api python scripts/build_index.py --embed --store chroma --bm25
```

### Mise à jour

```bash
git pull
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod up -d --build
```

### Données et sauvegardes

`data/`, `config/` et `prompts/` sont montés en volume. Sauvegarder `data/` et `.env.prod`
avant toute mise à jour. Voir [deployment.md](./deployment.md) pour Traefik, HTTPS et les
sauvegardes.
