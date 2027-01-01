"""Tests for RecipeSettings.language.

One setting decides two things, because they are the same fact: the words a
renderer emits and the way that language writes numbers.

The default stays English with the "." the Cooklang grammar calls a number,
so nothing changes for a caller that does not ask for a language.
"""

import pytest

from pycooklang import CooklangParser
from pycooklang.parser import RecipeSettings, latex_document, read_cook


def parser_for(language: str) -> CooklangParser:
    return CooklangParser(settings=RecipeSettings(language=language))


# ---------------------------------------------------------------------------
# The words of a language
# ---------------------------------------------------------------------------


def test_german_words():
    settings = RecipeSettings(language="de")
    assert settings.ingredients_heading == "Zutaten"
    assert settings.equipment_heading == "Geräte"
    assert settings.instructions_heading == "Zubereitung"
    assert settings.optional_marker == "(optional)"
    assert settings.default_title == "Rezept"
    assert settings.image_alt_template == "Rezeptbild für {title}"
    assert settings.collection_title() == "Rezeptsammlung"


def test_french_spanish_italian_words():
    assert RecipeSettings(language="fr").ingredients_heading == "Ingrédients"
    assert RecipeSettings(language="es").ingredients_heading == "Ingredientes"
    assert RecipeSettings(language="it").ingredients_heading == "Ingredienti"


def test_a_region_selects_its_language():
    for tag in ("de_DE", "de-AT", "DE", " de_de "):
        assert RecipeSettings(language=tag).ingredients_heading == "Zutaten"


def test_unknown_language_stays_english():
    settings = RecipeSettings(language="xx")
    assert settings.ingredients_heading == "Ingredients"
    assert settings.optional_marker == "(optional)"


def test_a_string_given_by_hand_wins_over_the_language():
    settings = RecipeSettings(language="de", ingredients_heading="Vorräte")
    assert settings.ingredients_heading == "Vorräte"
    assert settings.instructions_heading == "Zubereitung"


def test_default_settings_are_english():
    settings = RecipeSettings()
    assert settings.language == "en"
    assert settings.ingredients_heading == "Ingredients"
    assert settings.decimal_separator == "."


# ---------------------------------------------------------------------------
# The numbers of a language
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "language, separator",
    [
        ("en", "."),
        ("de", ","),
        ("de_DE", ","),
        ("fr", ","),
        ("es", ","),
        ("it", ","),
        ("pt-BR", ","),
        ("ru", ","),
        # languages that write numbers with a full stop
        ("ja", "."),
        ("zh", "."),
        ("ko", "."),
        ("hi", "."),
        ("th", "."),
        # the Arabic decimal separator is not a comma
        ("ar", "\u066b"),
        ("fa", "\u066b"),
    ],
)
def test_decimal_separator_follows_the_language(language, separator):
    assert RecipeSettings(language=language).decimal_separator == separator


def test_german_reads_a_comma_as_the_decimal_separator():
    ingredient = parser_for("de").parse("Nimm @sahne{1,5%l}.").ingredients[0]
    assert (ingredient.quantity, ingredient.unit) == (1.5, "l")


def test_english_keeps_a_comma_a_text_quantity():
    """The grammar has no decimal comma, so English leaves it as written."""
    ingredient = CooklangParser().parse("@sahne{1,5%l}").ingredients[0]
    assert (ingredient.quantity, ingredient.unit) == ("1,5", "l")


@pytest.mark.parametrize("language", ["de", "fr", "es", "it"])
def test_a_full_stop_is_still_a_number_of_the_language(language):
    """In German "1.5" groups thousands, so it is never turned into 1500."""
    ingredient = parser_for(language).parse("@sahne{1.5%l}").ingredients[0]
    assert ingredient.quantity == 1.5


def test_a_comma_that_is_not_a_decimal_separator_stays_text():
    ingredient = parser_for("de").parse("@mehl{1,5,5%g}").ingredients[0]
    assert ingredient.quantity == "1,5,5"


def test_a_timer_reads_the_separator_too():
    timers = parser_for("de").parse("Koche ~{1,5%h}.").timers
    assert [(t.duration, t.unit) for t in timers] == [(1.5, "h")]


# ---------------------------------------------------------------------------
# Rendering: the words and the numbers go out together
# ---------------------------------------------------------------------------


def test_german_markdown():
    recipe = parser_for("de").parse("Nimm @?Sahne{1,5%l} und koche ~{1,5%h}.")
    markdown = recipe.to_markdown()
    assert "## Zutaten" in markdown
    assert "- 1,5 l Sahne (optional)" in markdown
    assert "**1,5 l Sahne**" in markdown
    assert "**1,5 h**" in markdown
    assert "1.5" not in markdown


def test_german_html_and_plain_text():
    recipe = parser_for("de").parse("Nimm @Sahne{1,5%l}.")
    html = recipe.to_html()
    assert "<tr><td>1,5</td><td>l</td><td>Sahne</td></tr>" in html
    assert "1,5 l Sahne" in recipe.to_text()


def test_german_latex():
    recipe = parser_for("de").parse("Nimm @Sahne{1,5%l}.")
    latex = recipe.to_latex()
    assert "\\ingredient[1,5]{l}{Sahne}" in latex
    assert "1,5 l Sahne" in latex


def test_round_trip_keeps_the_number_as_written():
    """What a German cook writes goes out the same way."""
    recipe = parser_for("de").parse("@sahne{1,5%l}")
    assert str(recipe.ingredients[0]) == "1,5 l sahne"


def test_english_rendering_is_unchanged():
    recipe = CooklangParser().parse("Take @sahne{1.5%l}.")
    assert str(recipe.ingredients[0]) == "1.5 l sahne"


# ---------------------------------------------------------------------------
# The LaTeX document title
# ---------------------------------------------------------------------------


def test_latex_document_title_follows_the_language(tmp_path):
    path = tmp_path / "soup.cook"
    path.write_text("Boil @water{1%l}.", encoding="utf-8")
    recipe = read_cook(path, search_image=False)

    assert "\\title{Rezeptsammlung}" in latex_document([recipe], language="de")
    assert "\\title{Recipe Collection}" in latex_document([recipe])
    assert "\\title{Sammlung}" in latex_document(
        [recipe], title="Sammlung", language="de"
    )
