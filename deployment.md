# Kebaa — Déploiement

## Vue d'ensemble

Le projet contient aujourd'hui un pipeline d'ingestion batch (PDF → chunks) et les
briques de retrieval/génération. L'API FastAPI, le frontend Next.js et la persistance
relationnelle seront ajoutés dans les phases suivantes.

Deux modes de déploiement sont prévus :

1. **Pipeline batch** : exécution ponctuelle ou planifiée de l'ingestion sur un serveur.
2. **Application complète** (phase ultérieure) : API + frontend + Qdrant + base
   relationnelle derrière un reverse proxy HTTPS.

## Préparation du serveur

- Serveur Linux (Ubuntu/Debian recommandé).
- Docker Engine et Docker Compose installés.
- DNS configuré vers le serveur pour le domaine de l'application.
- Utilisateur dédié au déploiement, avec accès à Docker.

## Configuration et secrets

Copier `.env.example` vers `.env` sur le serveur, puis renseigner les secrets :

```bash
cp .env.example .env
chmod 600 .env
```

Secrets principaux :

- `GROQ_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_API_KEY`
- `QDRANT_API_KEY`
- `COHERE_API_KEY` (optionnel)
- `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`
- `ADMIN_API_KEY`

Ne jamais commiter `.env`. Pour GitHub Actions, utiliser
**Settings → Secrets and variables → Actions**.

Les paramètres non sensibles restent dans `config/llm_config.yaml` et
`config/retriever_config.yaml`, avec des profils `local`, `staging` et `prod`.

## Déploiement du pipeline d'ingestion

Construire l'image :

```bash
docker build -t kebaa-ingest .
```

Lancer l'ingestion en montant les données :

```bash
docker run --rm \
  --env-file .env \
  -e APP_ENV=prod \
  -v /srv/kebaa/data:/app/data \
  kebaa-ingest
```

Le `Dockerfile` installe `poppler-utils` et les dépendances Python, puis exécute
`scripts/build_index.py`. Les PDF doivent être présents dans `/srv/kebaa/data/raw/` sur
le serveur ; ils ne sont pas versionnés, seuls les liens de `sources.txt` le sont.

Pour une exécution planifiée, utiliser un timer systemd ou un cron :

```cron
0 3 * * 0 cd /srv/kebaa && docker run --rm --env-file .env -e APP_ENV=prod \
  -v /srv/kebaa/data:/app/data kebaa-ingest >> /var/log/kebaa-ingest.log 2>&1
```

## Services d'appui

Qdrant (profil `staging`/`prod`) :

```bash
docker run -d --name qdrant \
  -p 6333:6333 \
  -v qdrant_storage:/qdrant/storage \
  qdrant/qdrant
```

Ollama (profil `local` ou fallback) :

```bash
docker run -d --name ollama \
  -p 11434:11434 \
  -v ollama:/root/.ollama \
  ollama/ollama

docker exec -it ollama ollama pull llama3.1:8b
```

## Déploiement cible (API + frontend)

Une fois l'API et le frontend disponibles, le déploiement visé est un
`docker compose` avec :

- `api` : FastAPI exposé sur `8000`
- `frontend` : Next.js
- `qdrant` : index vectoriel
- `postgres` : persistance des conversations et feedback
- reverse proxy (Traefik ou Nginx) pour HTTPS

Le contrat d'API est déjà décrit dans
[`specs/001-assistant-juridique-sn/contracts/openapi.yaml`](specs/001-assistant-juridique-sn/contracts/openapi.yaml).

## CI/CD (cible)

Aucun workflow n'est encore versionné. Le pipeline visé :

1. Lint et tests (`ruff`, `mypy`, `pytest`).
2. Build de l'image Docker.
3. Push vers un registre (GHCR ou Docker Hub).
4. Déploiement sur le serveur via SSH ou runner auto-hébergé.
5. Redémarrage des services et vérification de `/health`.

Les secrets de déploiement doivent être stockés dans GitHub Actions, jamais dans le
dépôt.

## Sauvegardes

Sauvegarder régulièrement :

- `data/raw/` (PDF téléchargés)
- `data/processed/` (JSONL/Markdown générés)
- `data/vectordb/` (index local Chroma)
- `config/`
- la base relationnelle (phase ultérieure)
- les volumes Qdrant et Ollama

Exemple :

```bash
tar czf /backups/kebaa-$(date +%F).tar.gz \
  /srv/kebaa/data /srv/kebaa/config
```

Tester la restauration avant toute mise en production.

## Sécurité

- `.env` en `chmod 600`, jamais commité.
- Clés API révoquées si elles ont été exposées.
- Endpoints d'administration protégés par `X-Admin-Key` (phase API).
- CORS restreint aux domaines autorisés.
- Rate limiting par IP sur l'API.
- Logs sans données personnelles ; rétention 90 jours.
- Vérifier les droits de diffusion des PDF avant une mise en production publique.

## URLs

Remplacer `kebaa.example.com` par le domaine réel.

- Application : `https://kebaa.example.com`
- Documentation API : `https://kebaa.example.com/docs`
- Santé : `https://kebaa.example.com/api/v1/health`

## Rollback

Conserver les images taguées par version ou par commit :

```bash
docker tag kebaa-ingest kebaa-ingest:2026-12-04
docker tag kebaa-ingest kebaa-ingest:latest
```

En cas de problème, relancer l'image précédente et restaurer la sauvegarde de
`data/` correspondante.
