# Audit qualite du corpus — Kebaa

> Genere par `scripts/spike_data_audit.py` (spike jetable).
> Extraction : `pdftotext -raw` (PyMuPDF reste a valider en implementation).

## Synthese

| Document | Pages | Mots | Articles (titres) | Uniques | Doublons | Variantes | Refs texte | Sommaire | Page imprimee |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| `COCC.pdf` | 102 | 54,153 | 922 | 922 | 0 | AU/DCG:196 | 984 | 6 | 102/102 |
| `CODE-DE-LA-FAMILLE.pdf` | 109 | 72,651 | 852 | 852 | 0 | — | 1042 | 6 | 109/109 |
| `Code_electoral_partie_legislative.pdf` | 115 | 38,332 | 355 | 355 | 0 | — | 481 | 0 | 115/115 |
| `avant-projet-acte-uniforme-ohada-droit-du-travail.pdf` | 67 | 24,083 | 283 | 282 | 1 | — | 593 | 7 | 67/67 |
| `codedutravail.pdf` | 78 | 32,006 | 288 | 288 | 0 | — | 338 | 0 | 78/78 |
| `codepenal.pdf` | 108 | 50,669 | 530 | 530 | 0 | — | 571 | 0 | 108/108 |

## Detail par document

### COCC.pdf

- Pages : **102** · mots : **54,153** · caracteres : **352,819**
- Titres d'articles detectes (hors sommaire) : **922**
- Articles uniques : **922** · doublons reels : **0**
- Variantes de reference : **{'AU/DCG': 196}**
- Pages contenant au moins un article : **93** (9.04 article(s)/page)
- Pages de sommaire detectees : **6** [1, 2, 3, 4, 5, 6]
- Couverture pagination imprimee : **102/102** (ex. {1: 1, 2: 2, 3: 3, 4: 4, 5: 5})
- Premiers articles : `1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12`
- Derniers articles : `823, 824, 825, 826, 826-1, 826-2, 826-3, 826-4`
- Lignes repetees (en-tetes/pieds probables) :
  - `sénégal` (102 pages)
  - `nouveau code des obligations civiles et commerciales` (102 pages)
  - `section il` (26 pages)
  - `section premiere` (25 pages)

### CODE-DE-LA-FAMILLE.pdf

- Pages : **109** · mots : **72,651** · caracteres : **447,813**
- Titres d'articles detectes (hors sommaire) : **852**
- Articles uniques : **852** · doublons reels : **0**
- Variantes de reference : **aucune**
- Pages contenant au moins un article : **103** (7.82 article(s)/page)
- Pages de sommaire detectees : **6** [1, 2, 3, 4, 5, 6]
- Couverture pagination imprimee : **109/109** (ex. {1: 1, 2: 2, 3: 3, 4: 4, 5: 5})
- Premiers articles : `1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12`
- Derniers articles : `847, 848, 849, 850, 851, 852, 853, 854`
- Lignes repetees (en-tetes/pieds probables) :
  - `code de la famille` (109 pages)
  - `sénégalais` (109 pages)

### Code_electoral_partie_legislative.pdf

- Pages : **115** · mots : **38,332** · caracteres : **246,724**
- Titres d'articles detectes (hors sommaire) : **355**
- Articles uniques : **355** · doublons reels : **0**
- Variantes de reference : **aucune**
- Pages contenant au moins un article : **108** (3.09 article(s)/page)
- Pages de sommaire detectees : **0** []
- Couverture pagination imprimee : **115/115** (ex. {1: 1, 2: 2, 3: 3, 4: 4, 5: 5})
- Premiers articles : `L.1, L.2, L.3, L.4, L.5, L.6, L.7, L.8, L.9, L.10, L.11, L.12`
- Derniers articles : `L.348, L.349, L.350, L.351, L.352, L.353, L.354, L.355`

### avant-projet-acte-uniforme-ohada-droit-du-travail.pdf

- Pages : **67** · mots : **24,083** · caracteres : **205,201**
- Titres d'articles detectes (hors sommaire) : **283**
- Articles uniques : **282** · doublons reels : **1**
- Variantes de reference : **aucune**
- Pages contenant au moins un article : **59** (4.22 article(s)/page)
- Pages de sommaire detectees : **7** [1, 2, 3, 4, 5, 6, 7]
- Couverture pagination imprimee : **67/67** (ex. {1: 1, 2: 2, 3: 3, 4: 4, 5: 5})
- Premiers articles : `1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12`
- Derniers articles : `276, 277, 278, 279, 280, 281, 282, 283`
- Doublons (a disambiguar) : `{'86': 2}` pages `{'86': [25, 25]}`
- Lignes repetees (en-tetes/pieds probables) :
  - `audt_projet_02.10.2010.doc` (67 pages)

### codedutravail.pdf

- Pages : **78** · mots : **32,006** · caracteres : **206,574**
- Titres d'articles detectes (hors sommaire) : **288**
- Articles uniques : **288** · doublons reels : **0**
- Variantes de reference : **aucune**
- Pages contenant au moins un article : **73** (3.69 article(s)/page)
- Pages de sommaire detectees : **0** []
- Couverture pagination imprimee : **78/78** (ex. {1: 1, 2: 2, 3: 3, 4: 4, 5: 5})
- Premiers articles : `L.1, L.2, L.3, L.4, L.5, L.6, L.7, L.8, L.9, L.10, L.11, L.12`
- Derniers articles : `L.281, L.282, L.283, L.284, L.285, L.286, L.287, L.288`

### codepenal.pdf

- Pages : **108** · mots : **50,669** · caracteres : **310,179**
- Titres d'articles detectes (hors sommaire) : **530**
- Articles uniques : **530** · doublons reels : **0**
- Variantes de reference : **aucune**
- Pages contenant au moins un article : **104** (4.91 article(s)/page)
- Pages de sommaire detectees : **0** []
- Couverture pagination imprimee : **108/108** (ex. {1: 1, 2: 2, 3: 3, 4: 4, 5: 5})
- Premiers articles : `1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12`
- Derniers articles : `431-63, 431-64, 431-65, 432, 433, 434, 435, 436`

## Recommandations issues de l'audit

1. Supporter les sous-articles (`431-1`, `431 - 3`) dans la normalisation.
2. COCC : traiter `ARTICLE X AU/DCG` comme un texte distinct (metadata `reference`), pas un doublon.
3. Filtrer les references en corps de texte (`article 740 et suivants`).
4. Disambiguar les vrais doublons de numero (ex. OHADA `Article 86` repete) via `occurrence`/page.
5. Stocker `pdf_page` (canonique) et `printed_page` (si detectee) separement.
6. Exclure les pages de sommaire ; ne pas exclure les pages contenant `AU/DCG`.
7. Nettoyer les lignes repetees (en-tetes/pieds) et les césures avant chunking.
8. Comparer `pdftotext -raw` et PyMuPDF sur COCC et Code de la famille (2 colonnes).
