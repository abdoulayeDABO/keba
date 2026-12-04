# Constitution — Kebaa, assistant juridique sénégalais

> Version : 1.0.0
> Statut : ratifiée (phase de spécification)
> Portée : tout le projet `kebaa`

## Préambule

Kebaa est un assistant documentaire qui répond à des questions de droit sénégalais
en s'appuyant **exclusivement** sur un corpus de textes officiels indexé localement.
Il ne remplace pas un avocat et ne fournit pas de conseil juridique personnalisé.

Les principes ci-dessous sont **non négociables**. Toute évolution qui les contredit
doit être refusée ou faire l'objet d'un amendement explicite de cette constitution.

## Article I — Ancrage documentaire (grounded)

1. Une réponse ne peut être produite que si le contexte récupéré contient des passages
   pertinents au-dessus du seuil de pertinence configuré.
2. En l'absence de source suffisante, l'assistant répond explicitement
   « Je ne trouve pas cette information dans les textes indexés ».
3. Le LLM ne doit jamais compléter une réponse avec des connaissances externes au corpus.
4. Chaque affirmation juridique doit pouvoir être rattachée à un extrait source.

## Article II — Traçabilité et citation

1. Toute réponse cite : le **numéro d'article**, le **nom du code**, la **page** et
   l'**URL source** lorsque disponibles.
2. Chaque citation est vérifiée après génération : elle doit correspondre à un chunk
   réellement présent dans l'index.
3. Les extraits sources sont affichés à l'utilisateur, pas seulement mentionnés.
4. Les documents non en vigueur (ex. avant-projet OHADA) portent un statut explicite
   `projet` et sont signalés comme tels dans les réponses.

## Article III — Indépendance des fournisseurs

1. Le LLM, les embeddings et le stockage vectoriel sont interchangeables via configuration.
2. Aucun composant métier ne dépend d'un SDK propriétaire : les échanges passent par des
   interfaces internes stables.
3. Les fournisseurs sont exposés via des adaptateurs ; l'ajout d'un fournisseur ne doit
   pas modifier le pipeline RAG.
4. Le passage local ↔ cloud se fait par `APP_ENV` et fichiers de configuration, sans
   changement de code métier.

## Article IV — Développement piloté par la spécification

1. Aucune fonctionnalité n'est implémentée sans spec validée (`spec.md`) et plan
   (`plan.md`).
2. Les tâches sont tracées dans `tasks.md` et reliées aux exigences (`FR-*`, `NFR-*`).
3. Toute décision technique structurante est consignée dans `research.md`.
4. Les contrats d'API sont définis avant l'implémentation (`contracts/openapi.yaml`).
5. La définition de « terminé » inclut tests, évaluation et documentation.

## Article V — Qualité juridique du corpus

1. Le découpage se fait au niveau de l'**article**, avec métadonnées hiérarchiques
   (code, livre, titre, chapitre) et chevauchement maîtrisé pour les articles longs.
2. L'extraction préserve l'ordre de lecture (documents multi-colonnes inclus).
3. Les sommaires et tables des matières sont exclus de l'index de réponse.
4. La stratégie parent-document est utilisée : on recherche sur les alinéas, on répond
   avec l'article complet.
5. Le corpus est versionné et réingéré de façon incrémentale (hash de fichier).

## Article VI — Sécurité et conformité

1. Aucun secret (clé API, token) n'est commité. Les secrets vivent dans `.env` local ou
   dans le gestionnaire de secrets de l'environnement.
2. Les logs de conversation sont anonymisés ; aucune donnée personnelle n'est requise
   pour utiliser le service.
3. La rétention des conversations est limitée à 90 jours.
4. Un avertissement juridique est affiché en bas de chaque réponse.
5. Les endpoints d'administration (`/ingest`, `/eval`) sont protégés par une clé API.
6. Les droits de rediffusion des documents sources doivent être vérifiés avant toute
   mise en production publique.

## Article VII — Évaluation continue

1. Le retrieval est mesuré par Hit@k, MRR et NDCG@k sur un jeu de 30 à 50 questions.
2. La génération est mesurée par fidélité, pertinence et exactitude des citations (RAGAS).
3. Toute modification de prompt, de modèle ou de stratégie de retrieval déclenche une
   réévaluation.
4. Le feedback utilisateur (👍/👎) est collecté et réinjecté dans l'amélioration.

## Article VIII — Simplicité opérationnelle

1. En local : Chroma + embeddings locaux, sans dépendance à un service externe.
2. En production : Qdrant + APIs cloud, sans GPU dédié.
3. Déploiement via Docker Compose sur VPS.
4. L'observabilité repose sur des logs structurés et Langfuse.

## Amendements

Toute modification de cette constitution doit être datée, motivée et validée
explicitement avant application.
