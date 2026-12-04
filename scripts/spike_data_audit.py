"""Spike d'audit qualite du corpus Kebaa (jetable, hors production).

Extrait le texte des PDF de data/raw via `pdftotext -raw`, puis mesure :
- le nombre d'articles detectes par document et par variante de reference ;
- les doublons reels (numeros repetes dans la source) ;
- les pages de sommaire (a exclure de l'index de reponse) ;
- la couverture de la pagination imprimee (numero isole haut/bas de page) ;
- les en-tetes/pieds repetes.

Cas particuliers identifies :
- sous-articles `431-1`, `431 - 3` ;
- COCC : articles `ARTICLE 69` et `ARTICLE 69 AU/DCG` (deux textes reels) ;
- references en corps de texte (`article 740 et suivants`) a ne pas confondre.

Sortie : specs/001-assistant-juridique-sn/data-quality-report.{md,json}

Usage :
    python3 scripts/spike_data_audit.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "specs" / "001-assistant-juridique-sn"

# Titre d'article en debut de ligne.
# - alternative 1 : sous-article (431-1, 431 - 3)
# - alternative 2 : article simple, avec reference optionnelle (AU/DCG)
# Le lookahead exige un delimiteur apres le numero pour ignorer
# "article 740 et suivants" et "ARTICLE 69 AU/DCG" est gere par le groupe ref.
ARTICLE_RE = re.compile(
    r"""^\s*(?:ARTICLE|Article|ART\.?|Art\.?)\s+
        (?:
            (?:(?P<prefix1>L|LO|R|D)\.\s*)?
            (?P<num1>premier|\d+)\s*-\s*(?P<sub>\d+)
            (?:\s+(?P<ref1>AU/[A-Za-z]+))?
          |
            (?:(?P<prefix2>L|LO|R|D)\.\s*)?
            (?P<num2>premier|\d+(?:\s*(?:er|bis|ter))?)
            (?:\s+(?P<ref2>AU/[A-Za-z]+))?
            (?=\s*(?:[.\-–—:(]|$))
        )
    """,
    re.IGNORECASE | re.VERBOSE,
)

ANY_ARTICLE_RE = re.compile(
    r"""\b(?:article|art\.?)\s+
        (?:(?:L|LO|R|D)\.\s*)?
        (?:premier|\d+(?:\s*-\s*\d+)?)""",
    re.IGNORECASE | re.VERBOSE,
)

PRINTED_PAGE_RE = re.compile(r"\bpage\s+(\d+)\s*/\s*(\d+)\b", re.IGNORECASE)
STANDALONE_NUM_RE = re.compile(r"^\s*(\d{1,3})\s*$")
DOT_LEADER_RE = re.compile(r"\.{4,}")


def extract_text(pdf: Path) -> str:
    try:
        proc = subprocess.run(
            ["pdftotext", "-raw", "-enc", "UTF-8", str(pdf), "-"],
            capture_output=True,
            check=True,
        )
    except FileNotFoundError:
        sys.exit("pdftotext introuvable (paquet poppler-utils).")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Echec pdftotext sur {pdf.name}: {exc.stderr.decode(errors='ignore')}")
    return proc.stdout.decode("utf-8", errors="replace")


def normalize_article(
    prefix: str | None, number: str, sub: str | None, ref: str | None
) -> str:
    num = re.sub(r"\s+", "", number.strip().lower())
    if num == "premier":
        num = "1"
    num = re.sub(r"^(\d+)er$", r"\1", num)
    if sub:
        num = f"{num}-{sub}"
    prefix = (prefix or "").upper()
    key = f"{prefix}.{num}" if prefix else num
    if ref:
        key = f"{key}@{ref.upper()}"
    return key


def normalize_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip().lower())


def detect_printed_page(lines: list[str]) -> int | None:
    candidates: list[int] = []
    non_empty = [l for l in lines if l.strip()]
    for line in non_empty[:6] + non_empty[-6:]:
        m = STANDALONE_NUM_RE.match(line)
        if m:
            candidates.append(int(m.group(1)))
    return candidates[-1] if candidates else None


def audit_document(pdf: Path) -> dict:
    text = extract_text(pdf)
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]

    toc_pages: list[int] = []
    article_occurrences: list[dict] = []
    printed_pages: dict[int, int] = {}
    line_counter: Counter[str] = Counter()
    page_line_sets: list[set[str]] = []

    for page_index, page in enumerate(pages, start=1):
        lines = page.splitlines()
        page_line_sets.append({normalize_line(l) for l in lines if len(l.strip()) > 3})

        dot_leader_lines = sum(1 for l in lines if DOT_LEADER_RE.search(l))
        normalized_lines = {normalize_line(l) for l in lines if l.strip()}
        toc_headings = {"sommaire", "table des matieres", "table des matières", "sommaire general"}
        is_toc = bool(normalized_lines & toc_headings) or dot_leader_lines >= 5
        if is_toc:
            toc_pages.append(page_index)

        match = PRINTED_PAGE_RE.search(page)
        if match:
            printed_pages[page_index] = int(match.group(1))
        else:
            detected = detect_printed_page(lines)
            if detected is not None:
                printed_pages[page_index] = detected

        for line in lines:
            if DOT_LEADER_RE.search(line):
                continue
            m = ARTICLE_RE.match(line)
            if not m:
                continue
            prefix = m.group("prefix1") or m.group("prefix2")
            number = m.group("num1") or m.group("num2") or ""
            sub = m.group("sub")
            ref = m.group("ref1") or m.group("ref2")
            article_occurrences.append(
                {
                    "page": page_index,
                    "raw": line.strip()[:90],
                    "article": normalize_article(prefix, number, sub, ref),
                    "reference": ref.upper() if ref else None,
                    "toc": is_toc,
                }
            )

    for line_set in page_line_sets:
        for line in line_set:
            line_counter[line] += 1

    kept = [a for a in article_occurrences if not a["toc"]]
    ids = [a["article"] for a in kept]
    id_counts = Counter(ids)
    duplicates = {k: v for k, v in id_counts.items() if v > 1}
    duplicate_pages = {
        k: [a["page"] for a in kept if a["article"] == k][:10] for k in duplicates
    }
    refs = Counter(a["reference"] for a in kept if a["reference"])

    repeated_lines = [
        (line, count)
        for line, count in line_counter.most_common(15)
        if count >= max(3, len(pages) // 4) and len(line) < 120
    ]

    all_refs = len(ANY_ARTICLE_RE.findall(text))

    return {
        "file": pdf.name,
        "pages": len(pages),
        "chars": len(text),
        "words": len(text.split()),
        "article_headings": len(kept),
        "unique_articles": len(id_counts),
        "duplicate_article_ids": len(duplicates),
        "duplicate_examples": dict(list(duplicates.items())[:10]),
        "duplicate_pages": duplicate_pages,
        "reference_variants": dict(refs),
        "article_occurrences_anywhere": all_refs,
        "pages_with_article": len({a["page"] for a in kept}),
        "articles_per_page": round(len(kept) / max(1, len(pages)), 2),
        "toc_pages": toc_pages,
        "printed_page_coverage": f"{len(printed_pages)}/{len(pages)}",
        "printed_page_samples": dict(list(printed_pages.items())[:5]),
        "first_articles": ids[:12],
        "last_articles": ids[-8:],
        "repeated_lines": [{"line": l, "pages": c} for l, c in repeated_lines],
    }


def render_markdown(results: list[dict]) -> str:
    lines = [
        "# Audit qualite du corpus — Kebaa",
        "",
        "> Genere par `scripts/spike_data_audit.py` (spike jetable).",
        "> Extraction : `pdftotext -raw` (PyMuPDF reste a valider en implementation).",
        "",
        "## Synthese",
        "",
        "| Document | Pages | Mots | Articles (titres) | Uniques | Doublons | Variantes | Refs texte | Sommaire | Page imprimee |",
        "|---|---:|---:|---:|---:|---:|---|---:|---:|---:|",
    ]
    for r in results:
        variants = ", ".join(f"{k}:{v}" for k, v in r["reference_variants"].items()) or "—"
        lines.append(
            f"| `{r['file']}` | {r['pages']} | {r['words']:,} | {r['article_headings']} | "
            f"{r['unique_articles']} | {r['duplicate_article_ids']} | {variants} | "
            f"{r['article_occurrences_anywhere']} | {len(r['toc_pages'])} | "
            f"{r['printed_page_coverage']} |"
        )

    lines += ["", "## Detail par document", ""]
    for r in results:
        lines += [
            f"### {r['file']}",
            "",
            f"- Pages : **{r['pages']}** · mots : **{r['words']:,}** · caracteres : **{r['chars']:,}**",
            f"- Titres d'articles detectes (hors sommaire) : **{r['article_headings']}**",
            f"- Articles uniques : **{r['unique_articles']}** · doublons reels : **{r['duplicate_article_ids']}**",
            f"- Variantes de reference : **{r['reference_variants'] or 'aucune'}**",
            f"- Pages contenant au moins un article : **{r['pages_with_article']}** "
            f"({r['articles_per_page']} article(s)/page)",
            f"- Pages de sommaire detectees : **{len(r['toc_pages'])}** {r['toc_pages'][:12]}",
            f"- Couverture pagination imprimee : **{r['printed_page_coverage']}** "
            f"(ex. {r['printed_page_samples']})",
            f"- Premiers articles : `{', '.join(r['first_articles'])}`",
            f"- Derniers articles : `{', '.join(r['last_articles'])}`",
        ]
        if r["duplicate_examples"]:
            lines.append(f"- Doublons (a disambiguar) : `{r['duplicate_examples']}` pages `{r['duplicate_pages']}`")
        if r["repeated_lines"]:
            lines.append("- Lignes repetees (en-tetes/pieds probables) :")
            for item in r["repeated_lines"][:6]:
                lines.append(f"  - `{item['line'][:90]}` ({item['pages']} pages)")
        lines.append("")

    lines += [
        "## Recommandations issues de l'audit",
        "",
        "1. Supporter les sous-articles (`431-1`, `431 - 3`) dans la normalisation.",
        "2. COCC : traiter `ARTICLE X AU/DCG` comme un texte distinct (metadata `reference`), pas un doublon.",
        "3. Filtrer les references en corps de texte (`article 740 et suivants`).",
        "4. Disambiguar les vrais doublons de numero (ex. OHADA `Article 86` repete) via `occurrence`/page.",
        "5. Stocker `pdf_page` (canonique) et `printed_page` (si detectee) separement.",
        "6. Exclure les pages de sommaire ; ne pas exclure les pages contenant `AU/DCG`.",
        "7. Nettoyer les lignes repetees (en-tetes/pieds) et les césures avant chunking.",
        "8. Comparer `pdftotext -raw` et PyMuPDF sur COCC et Code de la famille (2 colonnes).",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    pdfs = sorted(RAW_DIR.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"Aucun PDF dans {RAW_DIR}")

    results = [audit_document(pdf) for pdf in pdfs]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUT_DIR / "data-quality-report.json"
    md_path = OUT_DIR / "data-quality-report.md"
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(results), encoding="utf-8")

    print(f"Rapport ecrit : {md_path}")
    print(f"Donnees brutes : {json_path}")
    print()
    for r in results:
        variants = ",".join(r["reference_variants"]) or "-"
        print(
            f"{r['file']:<55} pages={r['pages']:>3}  articles={r['article_headings']:>4}  "
            f"uniques={r['unique_articles']:>4}  doublons={r['duplicate_article_ids']:>3}  "
            f"variantes={variants:<8}  toc={len(r['toc_pages']):>2}  "
            f"page_imprimee={r['printed_page_coverage']}"
        )


if __name__ == "__main__":
    main()
