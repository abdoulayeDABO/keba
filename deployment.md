# Keba — Guide de déploiement

Déploiement conteneurisé de l'API FastAPI, du frontend Next.js et de Traefik en frontal.
Deux profils seulement : **test** (recette) et **prod** (production).

Guide avec et sans Docker : [deploy-docker-compose.md](./deploy-docker-compose.md).

---

## 1. Vue d'ensemble

```text
Internet
   │
   ▼
Traefik (:80 / :443)
   ├── /api/v1/  → API FastAPI (:8000)      # query, feedback, health, admin
   └── /         → Frontend Next.js (:3000) # pages + /api/chat, /api/suggestions
                        │
                        ├── data/processed/bm25.json
                        ├── data/vectordb/ (optionnel)
                        └── data/feedback.db
```

Traefik est le point d'entrée unique : un seul domaine public (donc pas de CORS côté
navigateur), routage, HTTPS et en-têtes de sécurité. On route **`/api/v1/`** vers
FastAPI, jamais tout `/api/`, car `/api/chat` et `/api/suggestions` appartiennent au
frontend Next.js.

---

## 2. Prérequis

- Docker Engine 24+ et Docker Compose v2.
- Un nom de domaine pointant vers le serveur (pour HTTPS).
- Un fournisseur d'inférence : cloud (Groq/OpenAI/Gemini) ou auto-hébergé (Ollama/vLLM).

---

## 3. Profils et fichiers de configuration

| Profil | Fichier env | Compose | Usage |
|---|---|---|---|
| `test` | `.env` (copie de `.env.example`) | `compose.yml` + `compose.override.yml` | Recette / développement |
| `prod` | `.env.prod` (secret) | `compose.yml` + `compose.prod.yml` | Production |

En production, le fournisseur d'inférence et celui des embeddings se choisissent
indépendamment dans `.env.prod` :

- **Auto-hébergé** : `LLM_BASE_URL=http://vllm:8000/v1` + `EMBEDDINGS_PROVIDER=fastembed`
  (modèles légers : `qwen2.5:1.5b-instruct`, `paraphrase-multilingual-MiniLM-L12-v2`).
- **Cloud** : `LLM_BASE_URL=https://api.groq.com/openai/v1` + `EMBEDDINGS_PROVIDER=openai`.
- **Mixte (défaut)** : LLM cloud + embeddings auto-hébergés.

> Changer de fournisseur/modèle d'**embeddings** change l'espace vectoriel : il faut
> reconstruire l'index (voir section 7). Changer le LLM d'inférence est libre.

```bash
cp .env.example .env.prod
chmod 600 .env.prod
```

Variables minimales en production :

| Variable | Rôle |
|---|---|
| `APP_ENV` | `prod` |
| `KEBA_HOST` | Domaine public (ex. `keba.example.com`) |
| `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY_ENV` | Fournisseur d'inférence |
| `GROQ_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY` | Clés cloud |
| `EMBEDDINGS_PROVIDER` / `EMBEDDINGS_MODEL` | Fournisseur d'embeddings |
| `ADMIN_API_KEY` | Protection des endpoints d'administration |
| `CORS_ORIGINS` | `https://keba.example.com` |
| `NEXT_PUBLIC_SITE_URL` | `https://keba.example.com` |

Les paramètres non sensibles restent dans `config/llm_config.yaml` et
`config/retriever_config.yaml`. Ne jamais commiter `.env.prod`.

---

## 4. Recette / développement

```bash
docker compose --env-file .env up --build

# logs et arrêt
docker compose --env-file .env logs -f api web
docker compose --env-file .env down
```

- Frontend : <http://localhost:3000> · API : <http://localhost:8000/docs>
- Hot reload via volumes montés.
- `APP_ENV=test`, Ollama sur `host.docker.internal:11434` (défini dans `.env`).

---

## 5. Production

```bash
# 1. Permissions du volume de données (l'API tourne en uid 10001)
mkdir -p data
sudo chown -R 10001:10001 data

# 2. Construire l'index si nécessaire
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod \
  run --rm api python scripts/build_index.py --bm25

# 3. Lancer
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod up -d --build

# 4. Vérification
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod ps
curl -fsS http://localhost/api/v1/health
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod logs -f traefik api web
```

Seul Traefik expose des ports (80/443). L'API et le frontend restent sur le réseau
interne. Le frontend est compilé avec `NEXT_PUBLIC_API_URL` vide : les appels navigateur
passent par le même domaine, donc par Traefik.

Le routage est défini dans les labels Docker de `compose.prod.yml`
(`Host(${KEBA_HOST}) && PathPrefix('/api/v1')` → API, le reste → Next.js). Comme
`KEBA_HOST` sert aussi à l'interpolation Compose, toujours lancer avec
`--env-file .env.prod`.

---

## 6. Traefik et HTTPS

Par défaut, Traefik écoute en HTTP sur le port `HTTP_PORT` (80). Pour activer HTTPS,
décommenter dans le service `traefik` de `compose.prod.yml` :

- l'entrypoint `websecure` (`:443`) et les ports correspondants ;
- la redirection HTTP → HTTPS ;
- le resolver ACME Let's Encrypt (email, stockage `acme.json`, challenge HTTP).

Puis relancer :

```bash
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod up -d --build
```

Les certificats sont renouvelés automatiquement par Traefik (pas de `certbot`).
Penser à ouvrir les ports 80 et 443 et à garder `acme.json` en `chmod 600`.

---

## 7. Données et ingestion

Les PDF et index ne sont pas dans l'image : ils vivent dans `data/`, monté dans le
conteneur. Construire les index depuis le conteneur API :

```bash
# chunks + BM25
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod \
  run --rm api python scripts/build_index.py --bm25
# chunks + BM25 + vecteurs Chroma (embeddings du fournisseur défini dans .env.prod)
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod \
  run --rm api python scripts/build_index.py --embed --store chroma --bm25
```

Image d'ingestion dédiée et exécution planifiée :

```bash
docker build -t keba-ingest .
docker run --rm --env-file .env.prod -v "$PWD/data:/app/data" keba-ingest
```

```cron
0 3 * * 0 cd /srv/keba && docker run --rm --env-file .env.prod -v /srv/keba/data:/app/data keba-ingest >> /var/log/keba-ingest.log 2>&1
```

Après une réingestion, redémarrer l'API pour recharger l'index :

```bash
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod restart api
```

---

## 8. Exploitation et rollback

```bash
# santé, logs, redémarrage
curl -fsS https://keba.example.com/api/v1/health
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod logs -f --tail=100 traefik api web
docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod restart api

# mise à jour applicative
git pull && docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod up -d --build
```

Tagger les images par version facilite le retour arrière :

```bash
docker tag keba-api:latest keba-api:2026-12-09
docker tag keba-web:latest keba-web:2026-12-09
```

---

## 9. Sauvegardes

```bash
tar czf /backups/keba-$(date +%F).tar.gz data config
```

Sauvegarder `data/raw` (PDF), `data/processed` (index), `data/vectordb`, `data/feedback.db`,
`config/` et `.env.prod` (dans un coffre-fort de secrets). Tester la restauration avant
toute mise en production.

---

## 10. Sécurité

- `.env.prod` en `chmod 600`, jamais commité ; révoquer toute clé exposée.
- Seul Traefik expose 80/443 ; API et frontend restent internes.
- `CORS_ORIGINS` limité au domaine réel ; `ADMIN_API_KEY` pour `/api/v1/admin`.
- Rate limiting par IP activé sur l'API.
- HTTPS obligatoire en production ; logs sans données personnelles.
- Vérifier les droits de diffusion des PDF avant une mise en production publique.

---

## 11. Dépannage

| Problème | Solution |
|---|---|
| `502 Bad Gateway` | L'API ou le frontend n'est pas démarré : `docker compose ... ps` et logs. |
| `/api/v1/health` en erreur | Vérifier `data/processed/bm25.json` puis `docker compose ... logs api`. |
| Feedback en erreur 500 | `sudo chown -R 10001:10001 data` (écriture de `feedback.db`). |
| Chat ou suggestions en 404 | Traefik doit router `/api/v1/` vers l'API, pas `/api/`. |
| Route Traefik absente | Lancer avec `--env-file .env.prod` (`KEBA_HOST` sert à l'interpolation). |
| Ancienne URL d'API dans le front | Rebuild du frontend : `NEXT_PUBLIC_*` est figé au build. |
| Erreur CORS | Aligner `CORS_ORIGINS` et le domaine public. |
| Ollama injoignable depuis Docker | En recette, vérifier `host.docker.internal` ; en prod, utiliser un fournisseur cloud ou vLLM sur le réseau Compose. |
