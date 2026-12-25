# Keba — Assistant juridique sénégalais

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![LangChain](https://img.shields.io/badge/LangChain-1.x-1C3C3C)](https://www.langchain.com)
[![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com)
[![Traefik](https://img.shields.io/badge/Traefik-v3-24A1C1?logo=traefikproxy&logoColor=white)](https://traefik.io)
[![License](https://img.shields.io/badge/License-MIT-green)](./LICENSE)

## Demo
<!-- Video Demo -->
<!-- <div align="center">
  <video src="demo.mp4" controls width="100%">
    <a href="demo.mp4">Watch the demo video</a>
  </video>
</div> -->

<!-- https://github.com/user-attachments/assets/be4980c8-be10-4aaf-8500-2833784b0621 -->
<video src="https://github.com/user-attachments/assets/be4980c8-be10-4aaf-8500-2833784b0621" width="100%" controls></video>

## Stack technique et fonctionnalités

- ⚡ [**FastAPI**](https://fastapi.tiangolo.com) pour l'API backend Python.
  - 🔍 [Pydantic](https://docs.pydantic.dev), utilisé par FastAPI, pour la validation des données et la gestion de la configuration.
  - 🦜 [LangChain](https://www.langchain.com) (`ChatOpenAI`) pour l'orchestration des LLM.
  - 🔎 [rank-bm25](https://github.com/dorianbrown/rank_bm25) pour la recherche lexicale.
  - 🧠 `fastembed` / OpenAI + Chroma / Qdrant pour la recherche dense (optionnelle).
  - 💾 SQLite pour le stockage local des retours utilisateurs.
- 🚀 [**Next.js 15**](https://nextjs.org) pour le frontend.
  - 💃 TypeScript, App Router et une stack frontend moderne.
  - 🎨 [Tailwind CSS](https://tailwindcss.com) et [shadcn/ui](https://ui.shadcn.com) pour les composants.
  - 🧩 AI Elements : `Prompt Input`, `Suggestion`, `Message`, `Sources`.
  - ⚡ Streaming SSE depuis l'API.
  - 🦇 Prise en charge du mode sombre.
- 🐋 [**Docker Compose**](https://www.docker.com) pour les services locaux et le déploiement auto-hébergé.
  - 📞 [Traefik](https://traefik.io) comme reverse proxy avec HTTPS automatique.
- 🔐 Deux profils seulement : `test` (recette) et `prod` (production).
- 🧠 En production, les fournisseurs d'inférence et d'embeddings se configurent indépendamment : auto-hébergé, cloud ou mixte.
- ✅ Tests avec [Pytest](https://pytest.org).
- 🧪 Ruff et Mypy pour la qualité du code.
- 📊 Évaluation du retrieval sur un jeu de 100 questions (Hit@k / MRR / NDCG@k).

### Captures d'écran

#### Accueil

![Accueil](img/accueil.png)

#### Accueil en mode sombre

![Accueil en mode sombre](img/accueil-dark.png)

#### Chat sourcé

![Chat sourcé](img/chat.png)

#### Suggestions

![Suggestions](img/suggestions.png)

## Développement

Documentation de développement : [development.md](./development.md).

Elle couvre le workflow local FastAPI et Next.js, les services Docker Compose,
la configuration `.env` et plus encore.

Le fichier `.env.example` est le modèle unique : `cp .env.example .env` en local
(recette) et `cp .env.example .env.prod` en production. Le frontend reçoit ce
même fichier racine via Docker Compose ; en local, il lit `frontend/.env.local`.

## Déploiement

Guide avec et sans Docker : [deploy-docker-compose.md](./deploy-docker-compose.md).
Runbook production (Traefik, secrets, sauvegardes) : [deployment.md](./deployment.md).

## Documentation

Documentation du pipeline et de l'architecture : [docs/pipeline.md](./docs/pipeline.md).

## Sécurité

- Ne jamais commiter `.env.prod` ni aucune clé d'API ; utiliser `.env.example` comme modèle et `chmod 600 .env.prod` sur le serveur.
- Les routes d'administration exigent l'en-tête `X-Admin-Key` (`ADMIN_API_KEY`).
- Restreindre `CORS_ORIGINS` aux domaines réellement utilisés.
- Seul Traefik expose les ports 80/443 ; l'API et le frontend restent sur le réseau interne.
- Activer HTTPS en production et ne pas écrire de données personnelles dans les logs.
- Vérifier les droits de rediffusion du corpus PDF avant toute mise en production publique.

## Licence

MIT License

Copyright (c) 2026 Keba contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
