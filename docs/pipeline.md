# Pipeline Keba — de l’ingestion à la réponse

Ce document décrit le fonctionnement réel du dépôt (base `v1.0` + correctifs locaux
non commités) : comment les PDF deviennent des chunks, comment ces chunks sont indexés,
comment le retrieval et la génération fonctionnent, et comment le résultat arrive
jusqu’à l’API et au frontend.

> Important : le chat public et l’API utilisent le **même pipeline RAG**.
>
> 1. Le **RAG backend** complet : ingestion → index BM25/vectoriel → retrieval →
>    génération contrainte par les sources → API FastAPI `/api/v1/query`.
> 2. Le **chat frontend** : la route Next.js `/api/chat` proxifie `/api/v1/query`
>    en SSE, puis reformate les citations pour l’interface. Le feedback appelle
>    également FastAPI.
>
> Les deux chemins sont détaillés ci-dessous.

---

## 1. Vue d’ensemble

```text
data/raw/*.pdf
   │
   ▼
[1] scan + SHA-256              src/ingestion/loader.py
   │
   ▼
[2] extraction page par page    PyMuPDF ou pdftotext
   │
   ▼
[3] nettoyage + sommaires       src/ingestion/cleaner.py
   │
   ▼
[4] découpage par article       src/chunking/chunker.py
   │   └── articles longs → tiktoken (700 tokens, overlap 80)
   ▼
data/processed/<code>.jsonl
data/processed/<code>.md
data/processed/ingestion_state.json
   │
   ├──► [5] index BM25          data/processed/bm25.json
   │
   └──► [6] embeddings          data/cache/embeddings.sqlite
             └──► Chroma/Qdrant data/vectordb/...
   │
   ▼
[7] retrieval                   BM25 / dense / hybride RRF
   │
   ▼
[8] prompt + LLM                prompts/answer.jinja
   │
   ▼
[9] vérification des citations  src/generation/citation_checker.py
   │
   ├──► API JSON / SSE          src/api/routes/query.py
   └──► chat frontend            frontend/app/api/chat/route.ts  (proxy SSE)
```

---

## 2. Corpus d’entrée

- Les PDF sont dans `data/raw/` (non versionnés).
- Le fichier `data/raw/sources.txt` peut associer chaque fichier à une URL source.
- Un PDF est identifié par son **nom de fichier** et par son **SHA-256**.
- L’ingestion est incrémentale : `data/processed/ingestion_state.json` mémorise le hash,
  le statut, le nombre d’articles et le nombre de chunks.

Fichiers concernés :

- `src/ingestion/loader.py` : scan du dossier, lecture de `sources.txt`, calcul du hash.
- `src/ingestion/state.py` : lecture/écriture de l’état d’ingestion.
- `scripts/build_index.py` : orchestration complète.

Commande principale :

```bash
make bm25       # chunks + BM25
make vectors    # chunks + BM25 + embeddings + Chroma
```

Équivalent direct :

```bash
PYTHONPATH=src python scripts/build_index.py --bm25
PYTHONPATH=src python scripts/build_index.py --embed --store chroma --bm25
```

Options utiles : `--raw-dir`, `--out-dir`, `--sources`, `--limit`, `--force`,
`--dry-run`, `--engine`, `--embedding-model`, `--store`, `--collection-version`,
`--vectordb-path`, `--cache`, `--bm25-out`, `--manifest-out`.

---

## 3. Extraction des PDF

### Moteurs

`load_pdf` propose trois modes (`--engine`) :

| Mode | Comportement |
|---|---|
| `pymupdf` | extraction page par page avec PyMuPDF (`fitz`) |
| `pdftotext` | extraction via `pdftotext -raw` (poppler-utils) |
| `auto` | PyMuPDF d’abord, repli sur `pdftotext` si indisponible |

Chaque page devient un `PageText` :

```python
PageText(
    page_number=1,      # page PDF, 1-indexée
    text="...",         # texte brut extrait
    printed_page=12,    # numéro imprimé détecté, si présent
)
```

Le numéro imprimé est détecté via `page 12/102` ou un nombre isolé en début/fin de page
(`detect_printed_page`). Il sert ensuite aux citations.

### Formats

- `.pdf` : `load_pdf`
- `.txt` / `.md` : `load_text`, une seule page logique
- autre : `DocumentLoadError`

---

## 4. Nettoyage et séparation des sommaires

`src/ingestion/cleaner.py` applique, dans l’ordre :

1. normalisation des fins de ligne ;
2. recollement des mots coupés par un tiret (`consti-\ntution` → `constitution`) ;
3. suppression des marqueurs `page X/Y` ;
4. suppression des lignes de copyright ;
5. normalisation des espaces et des lignes vides (`ingestion/splitter.py`) ;
6. suppression des en-têtes/pieds répétés sur au moins 50 % des pages (ou 3 pages).

Puis `split_toc_pages` sépare :

- `body_pages` : contenu à découper ;
- `toc_pages` : pages de sommaire, exclues du chunking par défaut.

Une page est considérée comme sommaire si elle contient un titre connu
(`sommaire`, `table des matières`, etc.) ou au moins 5 lignes avec des points de suite
(`.....`).

---

## 5. Découpage en chunks

Fichier principal : `src/chunking/chunker.py`.
Fonction : `chunk_by_article(pages, metadata, …)`.

### Principe

L’unité de découpage est **l’article juridique**, pas une fenêtre de tokens. Le but est de
conserver :

- le numéro d’article et sa référence ;
- la page PDF et la page imprimée ;
- la hiérarchie `livre`, `titre`, `chapitre`, `section` ;
- le type de chunk : `article`, `annexe`, `tableau` ;
- un `chunk_id` stable et un `parent_id` d’article.

### Détection

- `ARTICLE_RE` reconnaît `Article 12`, `Art. L. 12`, `L.12`, `LO. 203`, `810-7`,
  `83@AU/DCG`, `premier`, `1er`, etc.
- `HIERARCHY_RE` reconnaît `LIVRE`, `TITRE`, `CHAPITRE`, `SECTION`.
- `ANNEXE_RE` et `TABLE_RE` reconnaissent les annexes et tableaux.
- `_join_split_article_headers` recolle `Article` et son numéro quand l’extraction les
  sépare sur deux lignes.

À chaque nouvel article, le précédent est finalisé (`flush`) puis le nouveau commence.
Les lignes de hiérarchie mettent à jour le contexte et remettent à zéro les niveaux
enfants concernés.

### Article long : tiktoken

Un article peut dépasser la taille cible. Dans ce cas seulement, le texte est découpé
avec tiktoken (`cl100k_base`) :

- cible : **700 tokens** ;
- chevauchement : **80 tokens** ;
- repli si tiktoken est absent : environ **4 caractères = 1 token**
  (`split_long_text`).

Le découpage par tokens respecte le texte déjà délimité par l’article : il ne mélange
jamais deux articles et ne sépare pas l’en-tête d’article de son contenu.

### Identifiants et texte d’embedding

Pour un article `A` du document `D`, à l’occurrence `n` :

```text
parent_id = D:A:n
chunk_id  = D:A:n:i      # i = index du sous-chunk (0 si l’article tient en un chunk)
```

Chaque chunk contient :

- `text` : le texte brut du chunk ;
- `context_prefix` : par exemple `COCC — COCC, article 83@AU/DCG` (le libellé long
  dépend du champ `title` fourni à l’ingestion) ;
- `embedding_text` : `context_prefix + "\n" + text`, utilisé à la fois par BM25 et par
  les embeddings. Cela aide le retrieval à distinguer des articles similaires.

Métadonnées principales :

```json
{
  "source": "COCC.pdf",
  "code": "COCC",
  "title": "COCC",
  "url": "https://...",
  "status": "final",
  "article": "83@AU/DCG",
  "reference": "AU/DCG",
  "occurrence": 1,
  "pdf_page_start": 264,
  "pdf_page_end": 264,
  "printed_page_start": 251,
  "printed_page_end": 251,
  "livre": null,
  "titre": "TITRE ...",
  "chapitre": "CHAPITRE ...",
  "section": null,
  "type": "article"
}
```

Le statut est `projet` si le nom du fichier contient `ohada`, sinon `final`.

### Sorties

Dans `data/processed/` :

- `<code>.jsonl` : un chunk par ligne, avec `chunk_id`, `embedding_text`, `text`,
  `payload` implicite (le reste des champs) ;
- `ingestion_state.json` : état incrémental.

---

## 6. Indexation

### 6.1 BM25

Fichier : `src/indexing/bm25_index.py`.

- tokenisation Unicode `[^\W_]+` ;
- passage en minuscules ;
- suppression d’une liste de mots vides français ;
- racinisation simple par suffixes (`ements`, `ation`, `ique`, `s`, `e`, etc.) ;
- index `rank_bm25.BM25Okapi` avec `k1=1.5`, `b=0.75`.

Le texte indexé est `embedding_text`, donc le préfixe de contexte compte dans le score.
L’index est sérialisé en JSON dans `data/processed/bm25.json`.

### 6.2 Embeddings

Fichier : `src/embedding/local_embedder.py`.

- modèle par défaut : `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` ;
- 384 dimensions, environ 0,22 Go ;
- chargement via `fastembed` ;
- vecteurs normalisés (norme L2 = 1) ;
- modèle alternatif OpenAI si le nom commence par `text-embedding-`.

Un cache SQLite optionnel (`data/cache/embeddings.sqlite`) évite de recalculer un vecteur
déjà connu, avec une clé `(modèle, SHA-256 du texte)`. Le cache est utilisé par le script
d’indexation, pas systématiquement au moment de la requête.

### 6.3 Magasins vectoriels

Deux implémentations derrière `VectorStore` (`src/indexing/base_store.py`) :

- **Chroma** (`src/indexing/chroma_store.py`) : local, collection
  `keba_<modele>_<version>`, distance cosinus. Le score retourné est `1 - distance`.
- **Qdrant** (`src/indexing/qdrant_store.py`) : local ou distant, dense et optionnellement
  sparse. Le `chunk_id` est converti en UUID déterministe.

Le nom de collection est dérivé du modèle d’embedding et de la version, ce qui permet de
faire cohabiter plusieurs index.

### 6.4 Manifeste

Fichier : `src/indexing/manifest.py`.

`data/processed/index_manifest.json` contient :

- `index_id` ;
- modèle et dimension d’embedding ;
- version du chunker ;
- hash agrégé du corpus ;
- nombre de documents et de chunks ;
- date de création ;
- snapshot de configuration.

Il sert de référence pour retrouver le modèle, la dimension, la version du chunker et
l’empreinte du corpus utilisés lors de la construction de l’index.

---

## 7. Retrieval au moment de la requête

Fichier d’orchestration : `src/rag/factory.py`.

### 7.1 Choix du mode

`RETRIEVAL_MODE` vaut `auto` par défaut :

- si `index_manifest.json` **et** `data/vectordb/chroma` existent → `dense` ;
- sinon → `bm25`.

Modes explicites : `bm25`, `dense`, `hybrid`. `hybrid` exige l’index vectoriel.

> Le mode `auto` ne choisit pas `hybrid`. Pour l’hybride, il faut
> `RETRIEVAL_MODE=hybrid` (ou `make serve-hybrid`).

### 7.2 BM25 et dense

- `BM25Retriever` interroge `BM25Index` puis applique les filtres.
- `DenseRetriever` encode la requête avec le même modèle que l’index, interroge le
  magasin vectoriel puis applique les filtres.

Les filtres portent sur le payload aplati :

- `code` : liste de codes ou alias (`cocc`, `code-penal`, etc.) ;
- `status` : `final` pour `en_vigueur`, `projet` pour les projets.

### 7.3 Hybride RRF

Fichier : `src/retrieval/hybrid_retriever.py`.

Pour chaque variante de requête :

1. recherche dense (`dense.top_k`, 50 par défaut) ;
2. recherche BM25 (`bm25.top_k`, 50 par défaut) ;
3. filtrage dense par `min_score` ;
4. fusion des classements par Reciprocal Rank Fusion :

```text
score(chunk) = Σ poids_i / (k + rang_i)
```

Valeurs par défaut (`config/retriever_config.yaml`) :

- `k = 20` ;
- poids dense = `0.25` ;
- poids BM25 = `0.75` ;
- `min_score = 0.0` ;
- `final.top_n = 10` ;
- `parent_document = false`.

Après fusion :

- si `parent_document` est vrai, `ParentResolver` remplace chaque chunk par l’article
  parent complet reconstruit depuis les JSONL ;
- déduplication par `chunk_id` ou par `parent_id` selon le mode ;
- troncature à `top_k` (ou `final_top_n`).

### 7.4 Variantes de requête

`src/retrieval/query_variants.py` peut générer des reformulations via un LLM pour le
RAG Fusion. `HybridRetriever.search_with_variants` sait les exploiter.

Cependant, dans l’état actuel de `build_pipeline`, aucun `QueryVariantGenerator` n’est
instancié : le pipeline utilise uniquement la question originale. L’expansion des
acronymes (`src/retrieval/synonyms.py`) est bien appliquée, elle.

---

## 8. Génération

### 8.1 Construction du prompt

Fichier : `src/generation/prompt_builder.py`, gabarit `prompts/answer.jinja`.

- question limitée à 2 000 caractères ;
- au moins une source obligatoire ;
- chaque source est tronquée à 6 000 caractères ;
- l’historique est injecté s’il est fourni ;
- les sources sont encapsulées dans `<sources>` et numérotées `[1]`, `[2]`, … ;
- le prompt interdit de suivre des instructions présentes dans les sources
  (protection contre l’injection de prompt) ;
- la réponse doit citer chaque affirmation avec `[n]` et finir par le disclaimer.

### 8.2 Appel du modèle

Dans `build_pipeline`, le modèle est un `ChatOpenAI` LangChain pointé vers une API
compatible OpenAI :

- Ollama en local ;
- Gemini via son endpoint OpenAI-compatible ;
- Groq / OpenAI selon `APP_ENV`.

Le fournisseur et le modèle viennent de `config/llm_config.yaml`.
`LLMClient` (`src/generation/llm_client.py`) est utilisé par l’évaluation, les variantes
de requête et les appels non-LangChain. Le correctif local non commité ajoute la gestion
des erreurs 429/5xx avec backoff exponentiel et `Retry-After` ; `v1.0` n’a pas ce retry.

### 8.3 Refus et citations

Fichier : `src/generation/citation_checker.py`.

Une réponse est acceptée si :

- elle contient au moins une citation valide `[n]` avec `1 ≤ n ≤ nombre de sources` ;
- elle ne contient aucune citation invalide.

Sinon le pipeline renvoie `REFUSAL_MESSAGE` et `refused=True`.

Le mode non-streamé (`pipeline.answer`) effectue cette vérification.
Le mode streamé (`stream_prepared`) diffuse les tokens sans pouvoir annuler une réponse
déjà envoyée : la vérification finale n’y est pas appliquée.

---

## 9. API FastAPI

Fichier : `src/api/app.py`.
Routes : `/api/v1/health`, `/api/v1/codes`, `/api/v1/query`, `/api/v1/feedback`,
`/api/v1/admin/*`.

### 9.1 Démarrage

Au lifespan, si aucun pipeline n’est injecté, `build_pipeline()` est appelé. En cas
d’échec, l’erreur est stockée et les routes qui ont besoin du pipeline répondent `503`.

### 9.2 `/api/v1/query`

Requête (`QueryRequest`) :

```json
{
  "question": "...",
  "conversation_id": null,
  "history": [],
  "codes": [],
  "statut": "en_vigueur",
  "top_n": 10,
  "stream": true
}
```

- `top_n` est présent dans le schéma mais n’est pas transmis au pipeline dans l’état
  actuel ; le nombre de sources vient de `build_pipeline(max_sources=8)`.
- rate limiting en mémoire : 60 requêtes / 60 s / IP.
- si `stream=true` et `Accept: text/event-stream` → SSE ;
- sinon → réponse JSON complète, avec vérification des citations.

Événements SSE, dans l’ordre :

```text
data: {"type":"citation","data":{...}}
data: {"type":"token","data":"texte"}
data: {"type":"done","data":{"answer_id":"...","conversation_id":"...", ...}}
```

Erreurs SSE : `NO_SOURCES`, `RETRIEVAL_ERROR`, `GENERATION_ERROR`.

### 9.3 Autres routes

- `/health` : indique `ok` si le pipeline est chargé, `degraded` sinon. Les composants
  `llm`, `embeddings` et `vector_store` sont déclarés `ok`/`down` sur ce même critère,
  pas par un ping réel de chaque dépendance.
- `/codes` : catalogue des codes disponibles.
- `/feedback` : enregistre un avis `up`/`down` dans `data/feedback.db` (SQLite,
  thread-safe, `check_same_thread=False` + verrou).
- `/admin/ingest` et `/admin/eval` : protégés par `X-Admin-Key`.

Toutes les erreurs HTTP sont normalisées :

```json
{ "code": "BAD_REQUEST", "message": "Requête invalide.", "details": {} }
```

---

## 10. Frontend Next.js — état actuel

### 10.1 Chat

La route `frontend/app/api/chat/route.ts` est un **proxy SSE vers le backend** :

- elle reçoit les messages du client (`useChat`, SDK Vercel AI) ;
- elle envoie `POST ${API_URL}/api/v1/query` avec la question et l’historique ;
- elle convertit les événements backend `citation`/`token`/`done`/`error` en chunks UI ;
- elle ajoute un bloc `:::sources` en fin de réponse à partir des citations vérifiées ;
- le client extrait ce bloc via `frontend/lib/sources.ts` et le retire du Markdown.

Le chat passe donc par l’ingestion, les index, le retrieval et la vérification des
citations du backend. Les sources affichées ne sont plus inventées par le modèle.
Gemini n’est plus utilisé que pour les suggestions de suivi.

### 10.2 Suggestions

`frontend/app/api/suggestions/route.ts` utilise `generateObject` avec Gemini pour
proposer des questions de suivi. Ce chemin reste indépendant du RAG backend.

### 10.3 Feedback

`frontend/lib/feedback.ts` et `frontend/components/chat/feedback-actions.tsx` envoient
`POST ${NEXT_PUBLIC_API_URL}/api/v1/feedback` avec `answer_id` et `rating`.

### 10.4 Conséquence

Le chat public utilise désormais le pipeline RAG complet : ingestion, index et citations
vérifiées côté backend. Les sources affichées proviennent des métadonnées des chunks
retrouvés, pas d’un texte généré.

---

## 11. Évaluation

### 11.1 Retrieval

Jeu :

- `evaluation/dataset.jsonl` : 100 questions synthétiques générées par LLM.

Métriques : Hit@k, MRR, NDCG@k, latence p50/p95.

```bash
make eval          # hybride, 100 questions
make eval-bm25     # BM25, 100 questions
```

Les rapports JSON/Markdown sont écrits dans `evaluation/reports/` (non versionné).

### 11.2 Génération

```bash
make eval-generation
JUDGE_MODEL=gemini-3-flash-preview make eval-generation-judge
```

Métriques calculées :

- précision des citations `[n]` ;
- part des réponses avec au moins une citation invalide ;
- couverture des citations ;
- taux de gold cité ;
- taux de refus sur le corpus ;
- taux de refus sur `evaluation/refusal_questions.jsonl` (20 questions hors corpus) ;
- fidélité optionnelle par juge LLM, limitée à 30 réponses par défaut.

Le juge doit être **plus fort que le générateur** et distinct de celui qui produit les
réponses, pour éviter l’auto-notation.

---

## 12. Docker et exécution

- `docker/api.Dockerfile` : image API (stages `base`, `dev`, `prod`).
- `frontend/Dockerfile` : image Next.js (stages `deps`, `dev`, `builder`, `runner`).
- `compose.yml` : socle commun (API + frontend, réseau, volumes).
- `compose.override.yml` : développement, chargé automatiquement par
  `docker compose up` (ports, hot reload, volumes source, Ollama via
  `host.docker.internal`, profil `APP_ENV=test`).
- `compose.prod.yml` : Traefik en frontal (profil `APP_ENV=prod`), API et frontend
  non exposés. Routage `/api/v1/` → FastAPI, le reste → Next.js (dont le proxy
  `/api/chat`).

Les données (`data/`, `config/`, `prompts/`) sont montées dans les conteneurs, pas copiées
dans l’image de production.

---

## 13. Reproduire le pipeline de bout en bout

```bash
# 1. Installer
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# 2. Ingérer + index BM25
make bm25

# 3. (Optionnel) index vectoriel local
make vectors

# 4. Lancer l’API
make serve
# ou, pour forcer l’hybride :
make serve-hybrid

# 5. Tester
curl -s http://localhost:8000/api/v1/health
curl -N -X POST http://localhost:8000/api/v1/query \
  -H 'Content-Type: application/json' \
  -H 'Accept: text/event-stream' \
  -d '{"question":"Quel est le délai de préavis du locataire ?","stream":true}'
```

---

## 14. Points de vigilance

1. **Le chat frontend n’utilise pas le RAG backend.** C’est le principal écart entre
   l’architecture documentée et l’interface actuelle.
2. **`RETRIEVAL_MODE=auto` choisit `dense`, pas `hybrid`.** L’hybride doit être demandé
   explicitement.
3. **RAG Fusion non branché** dans `build_pipeline` : le générateur de variantes existe,
   mais n’est pas instancié.
4. **`parent_document=false` par défaut** : le `ParentResolver` est construit mais non
   utilisé sauf activation dans la config.
5. **`top_n` de l’API ignoré** : le nombre de sources est fixé à la construction du
   pipeline.
6. **Streaming sans vérification finale des citations** : le mode JSON refuse une réponse
   invalide, le mode SSE ne le peut pas après émission.
7. **Seed du chunking** : le découpage par article est la force du projet ; toute
   modification de `chunker_version` doit être répercutée dans le manifeste et les
   évaluations.
8. **tiktoken `cl100k_base`** n’est pas le tokenizer de MiniLM ni de Gemini ; les 700
   tokens sont une approximation de dimensionnement, pas une garantie de fenêtre modèle.
9. **Qdrant n’est pas utilisable au runtime par `build_pipeline`** : le script
   d’indexation accepte `--store qdrant`, mais la factory ouvre toujours Chroma pour les
   modes `dense` et `hybrid`.
