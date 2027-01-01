"""Tests for the language and script assumptions the parser makes.

Recipes are written in every language, so nothing here may depend on the
input being ASCII or English. Each block below documents one assumption the
parser used to make, and the cases it must handle now.

Every case is checked against the desired output, not against the current
one. Most of the bugs were silent - a braced form that did not match fell
back to the braced-less form, so the ingredient kept a truncated name and
lost its quantity with no warning.
"""

import unicodedata
from pathlib import Path

import pytest

from pycooklang import CooklangParser
from pycooklang.parser import RecipeSettings, latex_document, read_cook


def ingredients(parser: CooklangParser, text: str) -> list[tuple]:
    """Return (name, quantity, unit) for every ingredient in text."""
    return [(i.name, i.quantity, i.unit) for i in parser.parse(text).ingredients]


@pytest.fixture
def extended() -> CooklangParser:
    """Parser with RecipeSettings.extensions on.

    The Cooklang grammar has no full-width signs, decimal comma or vulgar
    fractions, so those are extensions a caller opts into. Plain
    CooklangParser() follows the grammar.
    """
    return CooklangParser(settings=RecipeSettings(extensions=True))


# ---------------------------------------------------------------------------
# Names with characters real recipes use
#
# The name pattern is [\w\s()/\\-], so a name with an apostrophe, an
# ampersand or a plus is cut short at that character: "@confectioner's
# sugar{50%g}" parses as the ingredient "confectioner" with no quantity.
# This hits English possessives as well as French and Italian elision.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@confectioner's sugar{50%g}", ("confectioner's sugar", 50, "g")),
        ("@l'ail{2%g}", ("l'ail", 2, "g")),
        ("@l’ail{2%g}", ("l’ail", 2, "g")),
        ("@sel & poivre{}", ("sel & poivre", None, None)),
        ("@tomate+basilic{}", ("tomate+basilic", None, None)),
        ("@shepherd's pie{1}", ("shepherd's pie", 1, None)),
    ],
)
def test_names_with_apostrophes_and_symbols(text, expected):
    assert ingredients(CooklangParser(), text) == [expected]


# ---------------------------------------------------------------------------
# Preparations with punctuation
#
# The short-hand preparation pattern is [\w\s.:]+, so a hyphen, a comma or
# an apostrophe ends it and the preparation is dropped: "@onion{1}(finely-
# chopped)" keeps its quantity but loses the preparation. English collocations
# ("finely-chopped", "cut into 2-3 cm pieces") fail as often as foreign ones.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@onion{1}(finely-chopped)", ("onion", 1, "finely-chopped")),
        (
            "@eggs{2}(zacht gekookt, fijngehakt)",
            ("eggs", 2, "zacht gekookt, fijngehakt"),
        ),
        (
            "@chicken{1}(cut into 2-3 cm pieces)",
            ("chicken", 1, "cut into 2-3 cm pieces"),
        ),
        ("@onion{1}(d'oignon nouveau)", ("onion", 1, "d'oignon nouveau")),
    ],
)
def test_preparations_with_punctuation(text, expected):
    ingredient = CooklangParser().parse(text).ingredients[0]
    assert (ingredient.name, ingredient.quantity, ingredient.preparation) == expected


# ---------------------------------------------------------------------------
# Decomposed accents (NFD), as saved by macOS and produced by some editors
#
# Combining marks are not part of \w, so "@crème fraîche{200%g}" saved in
# NFD parses as "cre" with no quantity. Composants that have no precomposed
# form stay decomposed even after normalisation, hence both the normalisation
# and the combining marks in the name pattern.
# ---------------------------------------------------------------------------


def test_decomposed_accents_from_macos():
    nfd = unicodedata.normalize("NFD", "@crème fraîche{200%g}")
    assert nfd != unicodedata.normalize("NFC", nfd), "test needs a decomposable input"
    assert ingredients(CooklangParser(), nfd) == [("crème fraîche", 200, "g")]


def test_combining_mark_without_precomposed_form():
    # Cyrillic и + combining acute has no single code point in NFC.
    text = "@" + "и\u0301" + "{2%g}"
    assert ingredients(CooklangParser(), text) == [("и\u0301", 2, "g")]


# ---------------------------------------------------------------------------
# Quantity formats
#
# The amount pattern is [\d.\/\-]+, so anything else drops the whole braced
# form: "/@milk{1,5%l}/" loses quantity and unit, and so do the range forms
# the spec spells out (en dash, em dash, spaces around the dash) and the
# locked quantity.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        # mixed numbers, named by the spec
        ("@garlic{1 1/2%cloves}", ("garlic", "1 1/2", "cloves")),
        # ranges: hyphen, en dash, em dash and spaces are all the same range
        ("@garlic{2 - 3%cloves}", ("garlic", "2-3", "cloves")),
        ("@garlic{2–3%cloves}", ("garlic", "2-3", "cloves")),
        ("@garlic{2—3%cloves}", ("garlic", "2-3", "cloves")),
        # locked quantity
        ("@salt{=1-2%tsp}", ("salt", "1-2", "tsp")),
    ],
)
def test_quantity_formats(text, expected):
    assert ingredients(CooklangParser(), text) == [expected]


@pytest.mark.parametrize(
    "text, expected",
    [
        # a decimal comma, as written in most of Europe and Latin America
        ("@milk{1,5%l}", ("milk", 1.5, "l")),
        # vulgar fractions, common in English cookbooks
        ("@salt{½%tsp}", ("salt", "1/2", "tsp")),
        ("@water{⅓%cup}", ("water", "1/3", "cup")),
    ],
)
def test_quantity_extensions(extended, text, expected):
    assert ingredients(extended, text) == [expected]


@pytest.mark.parametrize(
    "text, expected",
    [
        # not numbers to the grammar, so they stay the text they are written as
        ("@milk{1,5%l}", ("milk", "1,5", "l")),
        ("@salt{½%tsp}", ("salt", "½", "tsp")),
        ("@water{⅓%cup}", ("water", "⅓", "cup")),
        # no "%" means no unit: the braces hold a text quantity
        ("@water{170ml}", ("water", "170ml", None)),
        ("@salt{pinch}", ("salt", "pinch", None)),
        ("@chilli flakes{1-2 handfuls}", ("chilli flakes", "1-2 handfuls", None)),
        ("@chilli flakes{2-few}", ("chilli flakes", "2-few", None)),
    ],
)
def test_quantities_as_the_grammar_reads_them(text, expected):
    """The grammar splits quantity and unit at "%" and nothing else."""
    assert ingredients(CooklangParser(), text) == [expected]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@potato{2}", ("potato", 2, None)),
        ("@syrup{1/2%tbsp}", ("syrup", "1/2", "tbsp")),
        ("@yeast{1.6%g}", ("yeast", 1.6, "g")),
        ("@garlic{2-3%cloves}", ("garlic", "2-3", "cloves")),
        ("@salt{}", ("salt", None, None)),
        ("@pepper and salt", ("pepper", None, None)),
    ],
)
def test_quantity_formats_that_already_work(text, expected):
    assert ingredients(CooklangParser(), text) == [expected]


# ---------------------------------------------------------------------------
# Units that are not plain letters
#
# The unit pattern is [^\W\d_]+, so a unit with a space or a symbol drops the
# braced form, contradicting the README ("any other unit you want"). Free text
# in the braces becomes a text quantity, as the spec describes.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@milk{1%fl oz}", ("milk", 1, "fl oz")),
        ("@milk{1%°C}", ("milk", 1, "°C")),
        ("@water{1%g/100 ml}", ("water", 1, "g/100 ml")),
    ],
)
def test_units_that_are_not_plain_letters(text, expected):
    assert ingredients(CooklangParser(), text) == [expected]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@salt{to taste}", ("salt", "to taste", None)),
        ("@chilli flakes{1-2 handfuls}", ("chilli flakes", "1-2 handfuls", None)),
    ],
)
def test_text_quantities(text, expected):
    assert ingredients(CooklangParser(), text) == [expected]


# ---------------------------------------------------------------------------
# Encoding: UTF-8 byte order mark
#
# Files saved by Notepad or exported from a spreadsheet start with U+FEFF.
# It makes the first line "\ufeff---", so the YAML front matter is skipped and
# the title silently disappears.
# ---------------------------------------------------------------------------


def test_byte_order_mark_is_not_part_of_the_recipe():
    text = "\ufeff---\ntitle: Sopa de ajo\n---\n\nCuire @ail{2%g}."
    recipe = CooklangParser().parse(text)
    assert recipe.title == "Sopa de ajo"
    assert recipe.steps[0].text == "Cuire @ail{2%g}."


def test_read_cook_with_byte_order_mark(tmp_path):
    path = tmp_path / "sopa.cook"
    path.write_text(
        "---\ntitle: Sopa de ajo\n---\n\nCuire @ail{2%g}.", encoding="utf-8-sig"
    )
    recipe = read_cook(path, search_image=False)
    assert recipe.title == "Sopa de ajo"


# ---------------------------------------------------------------------------
# Full-width markup typed with a CJK input method
#
# CJK keyboards produce ＠ ＃ ～ ｛ ｝ ％ （ ） and the full-width commas, none of
# which the patterns accept. Plain CJK content already works, so only the
# markup characters need folding.
# ---------------------------------------------------------------------------


def test_full_width_markup_is_not_part_of_the_grammar():
    """Without the extension, a full-width sign is plain text."""
    recipe = CooklangParser().parse("＠盐{10%克}")
    assert recipe.ingredients == []
    assert recipe.steps[0].text == "＠盐{10%克}"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("＠盐{10%克}", ("盐", 10, "克")),
        ("＃锅{}", None),
        ("@salt{10％g}", ("salt", 10, "g")),
        ("＠酱油{1%大さじ}", ("酱油", 1, "大さじ")),
    ],
)
def test_full_width_sigils(extended, text, expected):
    recipe = extended.parse(text)
    if text.startswith("＃"):
        assert [(c.name, c.quantity) for c in recipe.cookware] == [("锅", None)]
    else:
        assert [(i.name, i.quantity, i.unit) for i in recipe.ingredients] == [expected]


@pytest.mark.parametrize(
    "text, expected",
    [
        ("@onion{1}（gehackt）", ("onion", 1, "gehackt")),
        ("@eggs{2}(gekookt，fijn)", ("eggs", 2, "gekookt，fijn")),
        ("@海老{2}（殻をむく）", ("海老", 2, "殻をむく")),
    ],
)
def test_full_width_preparations(extended, text, expected):
    ingredient = extended.parse(text).ingredients[0]
    assert (ingredient.name, ingredient.quantity, ingredient.preparation) == expected


def test_full_width_timer(extended):
    timers = extended.parse("＠盐{1%克}を入れて～{10%分}煮る。").timers
    assert [(t.name, t.duration, t.unit) for t in timers] == [(None, 10, "分")]


# ---------------------------------------------------------------------------
# Output strings
#
# The headings and the "(optional)" marker are hardcoded English in every
# renderer. They should stay English by default but be configurable through
# RecipeSettings, and the LaTeX document title should not be one person's.
# ---------------------------------------------------------------------------


def test_output_defaults_stay_english():
    recipe = CooklangParser().parse(
        "Add @?cream{200%ml} and #pot{}.\n\nBoil ~{10%min}."
    )
    markdown = recipe.to_markdown()
    assert "## Ingredients" in markdown
    assert "## Equipment" in markdown
    assert "## Instructions" in markdown
    assert "(optional)" in markdown
    assert "\\begin{recipe}{Recipe}" in CooklangParser().parse("@water{1%l}").to_latex()


def test_localised_headings_and_optional_marker():
    settings = RecipeSettings(
        ingredients_heading="Zutaten",
        equipment_heading="Geräte",
        instructions_heading="Zubereitung",
        optional_marker="(freiwillig)",
    )
    parser = CooklangParser(settings=settings)
    recipe = parser.parse("Nimm @?Sahne{200%ml} in einen #Topf{}.\n\nKoche ~{10%min}.")

    markdown = recipe.to_markdown()
    assert "## Zutaten" in markdown
    assert "## Geräte" in markdown
    assert "## Zubereitung" in markdown
    assert "(freiwillig)" in markdown
    assert "## Ingredients" not in markdown
    assert "(optional)" not in markdown

    html = recipe.to_html()
    assert "<h2>Zutaten</h2>" in html
    assert "<h2>Geräte</h2>" in html
    assert "<h2>Zubereitung</h2>" in html


def test_localised_fallback_title_and_image_alt():
    settings = RecipeSettings(
        default_title="Rezept", image_alt_template="Rezeptbild für {title}"
    )
    parser = CooklangParser(settings=settings)
    recipe = parser.parse("Koche @Wasser{1%l}.")

    assert "\\begin{recipe}{Rezept}" in recipe.to_latex()
    assert 'alt="Rezeptbild für Rezept"' in recipe.to_html(image_path=Path("x.jpg"))


def test_latex_document_title_is_configurable(tmp_path):
    path = tmp_path / "soup.cook"
    path.write_text("Boil @water{1%l}.", encoding="utf-8")
    recipe = read_cook(path, search_image=False)

    assert "\\title{Sammlung}" in latex_document([recipe], title="Sammlung")
    default_document = latex_document([recipe])
    assert "\\title{Recipe Collection}" in default_document
    assert "PP's Recipe Collection" not in default_document


# ---------------------------------------------------------------------------
# Title inferred from the filename
#
# str.title() capitalises every word and hyphen/underscore become spaces, so
# "poulet à l'ail.cook" becomes "Poulet À L'Ail" and "dashi-パック.cook"
# becomes "Dashi パック". The filename should be kept as written, with
# underscores read as spaces.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "filename, expected",
    [
        ("poulet à l'ail.cook", "Poulet à l'ail"),
        ("sopa_de_ajo.cook", "Sopa de ajo"),
        ("zuccotto-della-nonna.cook", "Zuccotto-della-nonna"),
        ("dashi-パック.cook", "Dashi-パック"),
    ],
)
def test_title_inference_keeps_the_written_spelling(tmp_path, filename, expected):
    path = tmp_path / filename
    path.write_text("Cuire ~{10%min}.", encoding="utf-8")
    assert read_cook(path, search_image=False).title == expected


@pytest.mark.parametrize("filename", ["きんぴらごぼう.cook", "No Title.cook"])
def test_title_inference_that_already_works(tmp_path, filename):
    path = tmp_path / filename
    path.write_text("Cuire ~{10%min}.", encoding="utf-8")
    assert read_cook(path, search_image=False).title == filename.removesuffix(".cook")
