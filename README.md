# Kebaa — Assistant juridique sénégalais (RAG)

Assistant conversationnel francophone qui répond aux questions de droit sénégalais en
s'appuyant **exclusivement** sur un corpus de codes indexé localement. Chaque réponse est
sourcée (article, code, page, URL) et accompagnée d'un avertissement juridique.

> **Statut : socle RAG (P1–P3) opérationnel.** Les 6 codes sont chargés, nettoyés et
> découpés en chunks article/annexe/tableau. Embeddings locaux/cloud, cache SQLite, index
> Chroma/Qdrant, BM25, manifeste, variantes de requête et retrieval hybride RRF en place.

## Documentation

| Document | Contenu |
|---|---|
| [`specs/001-assistant-juridique-sn/spec.md`](specs/001-assistant-juridique-sn/spec.md) | Exigences, user stories, critères d'acceptation |
| [`specs/001-assistant-juridique-sn/plan.md`](specs/001-assistant-juridique-sn/plan.md) | Architecture, stack, phases |
| [`specs/001-assistant-juridique-sn/data-model.md`](specs/001-assistant-juridique-sn/data-model.md) | Entités et schémas d'index |
| [`specs/001-assistant-juridique-sn/research.md`](specs/001-assistant-juridique-sn/research.md) | Décisions techniques (ADR) |
| [`specs/001-assistant-juridique-sn/contracts/openapi.yaml`](specs/001-assistant-juridique-sn/contracts/openapi.yaml) | Contrat d'API |
| [`specs/001-assistant-juridique-sn/tasks.md`](specs/001-assistant-juridique-sn/tasks.md) | Tâches d'implémentation |
| [`specs/001-assistant-juridique-sn/quickstart.md`](specs/001-assistant-juridique-sn/quickstart.md) | Commandes cibles |
| [`development.md`](development.md) | Installation, développement local, tests |
| [`deployment.md`](deployment.md) | Déploiement serveur, Docker, secrets |
| [`specs/001-assistant-juridique-sn/data-quality-report.md`](specs/001-assistant-juridique-sn/data-quality-report.md) | Audit réel du corpus (spike) |

## Architecture cible

- **Ingestion** : PDF → PyMuPDF/pdftotext → nettoyage → 1 chunk = 1 article (+ alinéas,
  700 tokens / 80 overlap) → JSONL/Markdown, avec état incrémental.
- **Index** : embeddings (local `bge-m3` / cloud `text-embedding-3-large`) + BM25 →
  Chroma (local) / Qdrant (prod), collections versionnées et manifeste reproductible.
- **Retrieval** : RAG Fusion (4 variantes) → dense + BM25 → RRF k=60 (0.6/0.4).
- **Génération** : LLM OpenAI-compatible (Ollama, Groq, OpenAI, Mistral, Azure) → réponse
  citée, refus si sources insuffisantes.
- **API** : FastAPI `/api/v1` + SSE.
- **Persistance** : cache d'embeddings SQLite ; conversations/feedback prévus en phase ultérieure.
- **Frontend** : Next.js.
- **Éval** : RAGAS + Hit@k/MRR/NDCG@k.

## Corpus

6 PDF dans `data/raw` (~579 pages) : Code du travail, Code pénal, Code de la famille,
COCC, Code électoral (partie législative), avant-projet OHADA (statut `projet`).
Les URLs d'origine sont dans `data/raw/sources.txt`.

## Sécurité

- Ne jamais commiter de secrets. Utiliser `.env` (voir `.env.example`).
- Les clés API précédemment présentes dans ce fichier **doivent être révoquées**.
- Les endpoints d'administration sont protégés par `X-Admin-Key`.

## Avertissement

Kebaa fournit une information juridique sourcée, **pas un conseil juridique**. Consultez un
professionnel du droit pour toute décision personnelle.
