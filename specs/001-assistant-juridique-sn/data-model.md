# Modèle de données — Kebaa

> Dépend de : `spec.md`, `plan.md`
> Ce document définit les entités, leurs champs et les schémas de stockage.

## 1. Vue d'ensemble

```
Document 1 ──── * Article (parent) 1 ──── * Chunk (enfant)
    │                                           │
    │                                           └── vecteur dense + termes BM25
    │
    └── métadonnées de source (URL, hash, statut)

Conversation 1 ──── * Turn
Query 1 ──── * QueryVariant
Query 1 ──── * RetrievalHit * ──── 1 Chunk
Answer 1 ──── * Citation * ──── 1 Chunk
Answer 1 ──── * Feedback
```

## 2. Entités

### 2.1 `Document`

Représente un fichier source (PDF) et ses métadonnées.

| Champ | Type | Obligatoire | Description |
|---|---|---|---|
| `document_id` | string | oui | Slug stable, ex. `code-du-travail` |
| `title` | string | oui | Titre lisible, ex. « Code du travail » |
| `filename` | string | oui | Nom du fichier dans `data/raw` |
| `source_url` | string | non | URL d'origine (`sources.txt`) |
| `sha256` | string | oui | Hash du fichier pour l'ingestion incrémentale |
| `downloaded_at` | date | non | Date de téléchargement |
| `version_date` | string | non | Version/date du texte juridique |
| `pages` | int | oui | Nombre de pages |
| `statut` | enum | oui | `en_vigueur` \| `projet` |
| `language` | string | oui | `fr` |
| `ingested_at` | datetime | oui | Dernière ingestion |
| `embedding_model` | string | oui | Modèle utilisé pour l'index courant |

### 2.2 `Article` (chunk parent)

Unité juridique de référence. Sert de contexte complet à la réponse.

| Champ | Type | Obligatoire | Description |
|---|---|---|---|
| `article_id` | string | oui | ex. `code-du-travail:L.1`, `cocc:69@AU/DCG` |
| `document_id` | string | oui | FK Document |
| `number` | string | oui | Numéro normalisé, ex. `L.1`, `1`, `431-1` |
| `number_raw` | string | oui | Forme d'origine, ex. `Article L.1.`, `ARTICLE 69 AU/DCG` |
| `reference` | string | non | Variante de référence, ex. `AU/DCG` (COCC) |
| `occurrence` | int | oui | Désambiguïsation des numéros répétés dans la source (ex. OHADA `86`) |
| `code` | string | oui | Nom du code |
| `livre` | string | non | Livre / partie |
| `titre` | string | non | Titre |
| `chapitre` | string | non | Chapitre |
| `section` | string | non | Section |
| `text` | string | oui | Texte complet de l'article |
| `pdf_page_start` | int | oui | Page PDF de début (canonique, 1-based) |
| `pdf_page_end` | int | non | Page PDF de fin |
| `printed_page_start` | int | non | Page imprimée de début (si détectée) |
| `printed_page_end` | int | non | Page imprimée de fin |
| `statut` | enum | oui | `en_vigueur` \| `projet` |
| `source_url` | string | non | URL source |
| `type` | enum | oui | `article` \| `tableau` \| `annexe` |

### 2.3 `Chunk` (enfant indexé)

Unité indexée (article entier si court, alinéa si long).

| Champ | Type | Obligatoire | Description |
|---|---|---|---|
| `chunk_id` | string | oui | Identifiant unique, ex. `...:L.1:1` |
| `parent_id` | string | oui | FK Article |
| `document_id` | string | oui | FK Document |
| `article` | string | oui | Numéro d'article |
| `reference` | string | non | Variante de référence, ex. `AU/DCG` |
| `occurrence` | int | oui | Désambiguïsation des numéros répétés |
| `alinea` | int | non | Numéro d'alinéa si découpé |
| `text` | string | oui | Texte du chunk (avec préfixe contexte) |
| `text_raw` | string | oui | Texte sans préfixe |
| `context_prefix` | string | oui | Code / titre / chapitre |
| `code` | string | oui | Nom du code |
| `pdf_page` | int | oui | Page PDF du chunk |
| `printed_page` | int | non | Page imprimée du chunk |
| `source_url` | string | non | URL source |
| `statut` | enum | oui | `en_vigueur` \| `projet` |
| `type` | enum | oui | `article` \| `tableau` \| `annexe` |
| `token_count` | int | oui | Taille mesurée avec le tokenizer du modèle |
| `position` | int | oui | Ordre dans l'article |

### 2.4 `Conversation` et `Turn`

| Champ (`Conversation`) | Type | Description |
|---|---|---|
| `conversation_id` | string (UUID) | Identifiant |
| `created_at` | datetime | Création |
| `expires_at` | datetime | Création + 90 jours |

| Champ (`Turn`) | Type | Description |
|---|---|---|
| `turn_id` | string | Identifiant |
| `conversation_id` | string | FK Conversation |
| `role` | enum | `user` \| `assistant` |
| `content` | string | Texte du tour |
| `created_at` | datetime | Horodatage |

### 2.5 `Query` et `QueryVariant`

| Champ (`Query`) | Type | Description |
|---|---|---|
| `query_id` | string | Identifiant |
| `raw_question` | string | Question utilisateur |
| `rewritten_question` | string | Question reformulée (multi-tours) |
| `codes_filter` | string[] | Filtre de codes |
| `status_filter` | enum | `en_vigueur` \| `projet` \| `all` |
| `top_n` | int | Nombre de passages demandés |
| `created_at` | datetime | Horodatage |

| Champ (`QueryVariant`) | Type | Description |
|---|---|---|
| `variant_id` | string | Identifiant |
| `query_id` | string | FK Query |
| `text` | string | Variante générée |
| `rank` | int | Ordre de génération |

### 2.6 `RetrievalHit`

| Champ | Type | Description |
|---|---|---|
| `hit_id` | string | Identifiant |
| `query_id` | string | FK Query |
| `variant_id` | string | FK QueryVariant (ou `dense`/`bm25`) |
| `chunk_id` | string | FK Chunk |
| `retriever` | enum | `dense` \| `bm25` |
| `rank` | int | Rang dans le retriever |
| `score` | float | Score brut |
| `rrf_score` | float | Score après fusion |
| `final_rank` | int | Rang final |

### 2.7 `Answer` et `Citation`

| Champ (`Answer`) | Type | Description |
|---|---|---|
| `answer_id` | string | Identifiant |
| `query_id` | string | FK Query |
| `content` | string | Réponse générée |
| `model` | string | Modèle LLM utilisé |
| `refused` | bool | Vrai si refus faute de sources |
| `latency_ms` | int | Latence |
| `created_at` | datetime | Horodatage |

| Champ (`Citation`) | Type | Description |
|---|---|---|
| `citation_id` | string | Identifiant |
| `answer_id` | string | FK Answer |
| `chunk_id` | string | FK Chunk |
| `article` | string | Numéro d'article |
| `code` | string | Nom du code |
| `page` | int | Page |
| `source_url` | string | URL |
| `verified` | bool | Citation retrouvée dans l'index |
| `excerpt` | string | Extrait affiché |

### 2.8 `Feedback`

| Champ | Type | Description |
|---|---|---|
| `feedback_id` | string | Identifiant |
| `answer_id` | string | FK Answer |
| `rating` | enum | `up` \| `down` |
| `comment` | string | Optionnel, anonymisé |
| `created_at` | datetime | Horodatage |
| `expires_at` | datetime | +90 jours |

### 2.9 `EvalCase` et `EvalRun`

| Champ (`EvalCase`) | Type | Description |
|---|---|---|
| `case_id` | string | Identifiant |
| `question` | string | Question de test |
| `expected_articles` | string[] | Articles attendus |
| `reference_answer` | string | Réponse de référence |
| `category` | string | Thème / code |

| Champ (`EvalRun`) | Type | Description |
|---|---|---|
| `run_id` | string | Identifiant |
| `created_at` | datetime | Date |
| `config_snapshot` | object | Modèles, top_k, seuils |
| `hit_at_k` | object | ex. `{5: 0.91, 10: 0.97}` |
| `mrr` | float | Mean Reciprocal Rank |
| `ndcg_at_k` | object | NDCG par k |
| `faithfulness` | float | RAGAS |
| `answer_relevancy` | float | RAGAS |
| `citation_accuracy` | float | Taux de citations valides |
| `latency_p50_ms` | int | Latence médiane |
| `latency_p95_ms` | int | Latence p95 |
| `cost_per_query_eur` | float | Coût moyen |

### 2.10 `IngestionState`

Persiste l'état d'ingestion pour la mise à jour incrémentale.

| Champ | Type | Description |
|---|---|---|
| `document_id` | string (PK) | FK Document |
| `sha256` | string | Hash du fichier au dernier traitement |
| `status` | enum | `pending` \| `processing` \| `done` \| `failed` |
| `last_run_id` | string | Run d'ingestion |
| `articles` | int | Nombre d'articles extraits |
| `chunks` | int | Nombre de chunks produits |
| `error` | string | Message d'erreur éventuel |
| `updated_at` | datetime | Dernière mise à jour |

### 2.11 `IndexManifest`

Décrit l'index pour la reproductibilité et la réindexation.

| Champ | Type | Description |
|---|---|---|
| `index_id` | string | ex. `kebaa_bge-m3_v1` |
| `embedding_model` | string | Modèle utilisé |
| `embedding_dim` | int | Dimension des vecteurs |
| `chunker_version` | string | Version de l'algorithme de découpage |
| `corpus_hash` | string | Hash global du corpus ingéré |
| `documents` | int | Nombre de documents |
| `chunks` | int | Nombre de chunks |
| `created_at` | datetime | Date de création |
| `config_snapshot` | object | Paramètres de retrieval/index |

### 2.12 Index de navigation (sommaires)

Les sommaires et tables des matières sont stockés dans un index séparé
(`navigation`) avec `document_id`, `page`, `titre`, `niveau`. Ils ne participent pas à la
génération de réponses mais servent à la navigation du frontend.

## 3. Schéma JSONL (`data/processed/<code>.jsonl`)

Une ligne = un article (parent). Les chunks enfants sont dérivés à l'indexation.

```json
{
  "document_id": "code-du-travail",
  "code": "Code du travail",
  "article_id": "code-du-travail:L.1",
  "number": "L.1",
  "number_raw": "Article L.1.",
  "reference": null,
  "occurrence": 1,
  "livre": null,
  "titre": null,
  "chapitre": null,
  "section": null,
  "text": "Article L.1. ...",
  "pdf_page_start": 4,
  "pdf_page_end": 4,
  "printed_page_start": 4,
  "printed_page_end": 4,
  "statut": "en_vigueur",
  "source_url": "https://justice.sec.gouv.sn/.../codedutravail.pdf",
  "type": "article",
  "hash": "sha256:..."
}
```

## 4. Schéma Chroma (local)

- Collection : `kebaa_<embedding_model_slug>_v1`
- `ids` : `chunk_id`
- `documents` : `text` (avec préfixe contexte)
- `embeddings` : vecteur L2-normalisé
- `metadatas` : `chunk_id`, `parent_id`, `document_id`, `article`, `reference`,
  `occurrence`, `alinea`, `code`, `pdf_page`, `printed_page`, `source_url`, `statut`,
  `type`, `token_count`
- Distance : cosinus.

## 5. Schéma Qdrant (production)

- Collection : `kebaa_<embedding_model_slug>_v1`
- Vecteur dense : dimension du modèle (bge-m3 = 1024), distance `Cosine`.
- Vecteur sparse : `bm25` (termes + poids) pour la recherche lexicale.
- Payload : mêmes métadonnées que Chroma.
- Filtres : `code`, `statut`, `document_id`, `type`.
- Index de payload sur `code`, `statut`, `document_id`.

## 6. Index BM25

- Local : `rank_bm25.BM25Okapi` construit en mémoire depuis les chunks, tokenizer FR +
  stemmer, persisté avec l'index.
- Production : vecteurs sparse Qdrant (`bm25`), générés à l'indexation.
- Champs indexés : `text_raw` (sans préfixe) pour éviter le biais du contexte.

## 7. Cache d'embeddings (SQLite)

| Champ | Type | Description |
|---|---|---|
| `key` | string (PK) | `sha256(text + model + model_version)` |
| `model` | string | Nom du modèle |
| `text_hash` | string | Hash du texte |
| `vector` | blob | Vecteur sérialisé (float32) |
| `dim` | int | Dimension |
| `created_at` | datetime | Date |

## 8. Règles d'intégrité

- `chunk.parent_id` doit référencer un `Article` existant.
- Un `Document` ne peut avoir deux `article_id` identiques ; l'unicité inclut `reference`
  et `occurrence` (ex. `cocc:69` vs `cocc:69@AU/DCG`, `ohada:86#1` vs `ohada:86#2`).
- Les numéros répétés dans la source sont conservés avec une `occurrence` croissante.
- Une `Citation.verified=false` ne doit jamais être affichée comme source valide.
- Les données de conversation et feedback expirent après 90 jours.
- L'index est immuable pour un couple (modèle d'embedding, version de corpus) ; toute
  modification crée une nouvelle version de collection.
