from __future__ import annotations

from chunking.chunker import chunk_by_article
from ingestion.loader import PageText


def _page(text: str, number: int = 1, printed: int | None = None) -> PageText:
    """Construit une page de texte factice avec son numéro et sa pagination imprimée."""
    return PageText(page_number=number, text=text, printed_page=printed)


def _single_article(heading: str) -> str:
    """Renvoie l'article extrait d'une page contenant un unique titre."""
    chunks = chunk_by_article([_page(f"{heading}\nContenu de l'article.")])
    assert len(chunks) == 1
    return chunks[0].article


def test_article_variants() -> None:
    """Vérifie la normalisation des différentes formes de numéros d'article."""
    assert _single_article("ARTICLE 1") == "1"
    assert _single_article("Article L. 1") == "L.1"
    assert _single_article("Article L. premier") == "L.1"
    assert _single_article("Article 1er") == "1"
    assert _single_article("ARTICLE PREMIER") == "1"
    assert _single_article("Article R. 2") == "R.2"
    assert _single_article("Article LO. 3") == "LO.3"
    assert _single_article("Article 431 - 3") == "431-3"


def test_split_article_header_is_rejoined() -> None:
    """Vérifie la reconstitution d'un en-tête d'article coupé sur plusieurs lignes."""
    chunks = chunk_by_article([_page("Article\nL.210.-\nContenu de l'article.")])

    assert len(chunks) == 1
    assert chunks[0].article == "L.210"


def test_au_dcg_reference_is_separate() -> None:
    """Vérifie la séparation de la référence AU/DCG du numéro d'article."""
    chunks = chunk_by_article([_page("ARTICLE 69 AU/DCG\nContenu.")])

    assert len(chunks) == 1
    assert chunks[0].article == "69@AU/DCG"
    assert chunks[0].reference == "AU/DCG"


def test_body_reference_is_not_a_heading() -> None:
    """Vérifie qu'une référence dans le corps du texte n'est pas traitée comme un titre."""
    chunks = chunk_by_article([_page("article 740 et suivants")])

    assert chunks == []


def test_toc_page_is_excluded() -> None:
    """Vérifie l'exclusion des pages de sommaire de la découpe."""
    pages = [
        _page("Sommaire\nArticle 1 .... 3", number=1),
        _page("Article 1\nContenu.", number=2),
    ]

    chunks = chunk_by_article(pages)

    assert [chunk.article for chunk in chunks] == ["1"]


def test_duplicate_article_gets_occurrence() -> None:
    """Vérifie l'attribution d'une occurrence distincte aux articles dupliqués."""
    pages = [
        _page("Article 86\nPremier texte.", number=1),
        _page("Article 86\nSecond texte.", number=2),
    ]

    chunks = chunk_by_article(pages)

    assert [chunk.occurrence for chunk in chunks] == [1, 2]
    assert chunks[0].parent_id != chunks[1].parent_id


def test_printed_page_is_kept() -> None:
    """Vérifie la conservation de la pagination imprimée dans les chunks."""
    chunks = chunk_by_article([_page("Article 1\nContenu.", printed=10)])

    assert chunks[0].printed_page_start == 10
    assert chunks[0].printed_page_end == 10


def test_context_prefix_and_embedding_text() -> None:
    """Vérifie la construction du préfixe de contexte et du texte d'embedding."""
    chunks = chunk_by_article(
        [_page("Article 1\nContenu.")],
        {"source": "codedutravail.pdf", "code": "Code du travail"},
    )

    assert chunks[0].context_prefix == "Code du travail, article 1"
    assert chunks[0].embedding_text.startswith("Code du travail, article 1\n")


def test_long_article_is_split_with_parent() -> None:
    """Vérifie la découpe d'un article long en chunks partageant le même parent."""
    chunks = chunk_by_article(
        [_page("Article 1\n" + "x" * 120)],
        {"code": "Test"},
        max_chars=40,
        overlap_chars=5,
    )

    assert len(chunks) > 1
    assert len({chunk.parent_id for chunk in chunks}) == 1
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))


def test_long_article_is_split_by_tokens() -> None:
    """Vérifie la découpe d'un article long selon un nombre de tokens."""
    chunks = chunk_by_article(
        [_page("Article 1\n" + "mot " * 200)],
        {"code": "Test"},
        max_tokens=20,
        overlap_tokens=5,
    )

    assert len(chunks) > 1
    assert len({chunk.parent_id for chunk in chunks}) == 1


def test_hierarchy_is_attached_and_reset() -> None:
    """Vérifie l'attachement et la réinitialisation de la hiérarchie entre livres."""
    pages = [
        _page(
            "LIVRE PREMIER\nTITRE I\nCHAPITRE II\nSECTION 1\nArticle 1\nContenu.",
            number=1,
        ),
        _page("LIVRE II\nArticle 2\nContenu.", number=2),
    ]

    chunks = chunk_by_article(pages)
    first, second = chunks

    assert first.livre == "LIVRE PREMIER"
    assert first.titre == "TITRE I"
    assert first.chapitre == "CHAPITRE II"
    assert first.section == "SECTION 1"
    assert second.livre == "LIVRE II"
    assert second.titre is None
    assert second.chapitre is None


def test_lowercase_titre_does_not_break_article() -> None:
    """Vérifie qu'un titre en minuscules ne rompt pas la découpe de l'article."""
    chunks = chunk_by_article(
        [_page("TITRE I\nArticle 1\nTitre de séjour\nSuite de l'article.")]
    )

    assert len(chunks) == 1
    assert "Titre de séjour" in chunks[0].text


def test_annexe_is_a_dedicated_chunk() -> None:
    """Vérifie qu'une annexe devient un chunk dédié de type annexe."""
    chunks = chunk_by_article(
        [_page("Article 1\nContenu.\nANNEXE I\nTexte de l'annexe.")]
    )

    assert [chunk.chunk_type for chunk in chunks] == ["article", "annexe"]
    assert chunks[1].article == "ANNEXE I"
    assert chunks[1].metadata["type"] == "annexe"


def test_tableau_is_a_dedicated_chunk() -> None:
    """Vérifie qu'un tableau devient un chunk dédié de type tableau."""
    chunks = chunk_by_article(
        [_page("Article 1\nContenu.\nTABLEAU 1\nLigne du tableau.")]
    )

    assert [chunk.chunk_type for chunk in chunks] == ["article", "tableau"]
    assert chunks[1].article == "TABLEAU 1"
