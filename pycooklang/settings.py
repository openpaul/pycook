"""Settings that decide how a recipe is parsed and rendered."""

import re
from dataclasses import dataclass

# Appended to an optional ingredient or cookware in every renderer.
_DEFAULT_OPTIONAL_MARKER = "(optional)"

# The words a renderer emits, per language. Anything a reader of the recipe
# writes themselves (ingredient names, section titles, units) is never
# translated; these are only the labels the library adds.
_ENGLISH = {
    "ingredients_heading": "Ingredients",
    "equipment_heading": "Equipment",
    "instructions_heading": "Instructions",
    "optional_marker": _DEFAULT_OPTIONAL_MARKER,
    "default_title": "Recipe",
    "image_alt_template": "Recipe Image for {title}",
    "collection_title": "Recipe Collection",
}

_LANGUAGE_STRINGS = {
    "de": {
        "ingredients_heading": "Zutaten",
        "equipment_heading": "Geräte",
        "instructions_heading": "Zubereitung",
        "optional_marker": "(optional)",
        "default_title": "Rezept",
        "image_alt_template": "Rezeptbild für {title}",
        "collection_title": "Rezeptsammlung",
    },
    "fr": {
        "ingredients_heading": "Ingrédients",
        "equipment_heading": "Matériel",
        "instructions_heading": "Préparation",
        "optional_marker": "(facultatif)",
        "default_title": "Recette",
        "image_alt_template": "Photo de la recette : {title}",
        "collection_title": "Recueil de recettes",
    },
    "es": {
        "ingredients_heading": "Ingredientes",
        "equipment_heading": "Utensilios",
        "instructions_heading": "Preparación",
        "optional_marker": "(opcional)",
        "default_title": "Receta",
        "image_alt_template": "Imagen de la receta: {title}",
        "collection_title": "Recetario",
    },
    "it": {
        "ingredients_heading": "Ingredienti",
        "equipment_heading": "Utensili",
        "instructions_heading": "Preparazione",
        "optional_marker": "(facoltativo)",
        "default_title": "Ricetta",
        "image_alt_template": "Foto della ricetta per {title}",
        "collection_title": "Raccolta di ricette",
    },
}

# Languages whose decimal separator is not a full stop. Everything else uses
# ".", which is also what the Cooklang grammar calls a number.
_DECIMAL_COMMA = frozenset(
    {
        "af",
        "bg",
        "ca",
        "cs",
        "da",
        "de",
        "el",
        "es",
        "et",
        "eu",
        "fi",
        "fr",
        "hr",
        "hu",
        "id",
        "is",
        "it",
        "lt",
        "lv",
        "nl",
        "no",
        "nb",
        "nn",
        "pl",
        "pt",
        "ro",
        "ru",
        "sk",
        "sl",
        "sr",
        "sv",
        "tr",
        "uk",
        "vi",
    }
)

_DECIMAL_ARABIC = frozenset({"ar", "fa", "ur"})

_DECIMAL_SEPARATOR = {
    **dict.fromkeys(_DECIMAL_COMMA, ","),
    # U+066B ARABIC DECIMAL SEPARATOR, not a comma
    **dict.fromkeys(_DECIMAL_ARABIC, "\u066b"),
}


def _language_code(language: str) -> str:
    """Return the ISO 639 part of a language tag.

    Examples:
        >>> _language_code("de_DE")
        'de'
        >>> _language_code("pt-BR")
        'pt'
        >>> _language_code("EN")
        'en'
    """
    return re.split(r"[-_]", language.strip().lower())[0]


@dataclass
class RecipeSettings:
    """Settings that affect recipe parsing and rendering.

    The defaults align with the Cooklang specification and are English,
    because the library cannot know which language a recipe is written in.
    ``language`` picks the words a renderer emits and the decimal separator
    that language writes numbers with:

        >>> RecipeSettings(language="de").ingredients_heading
        'Zutaten'
        >>> RecipeSettings(language="de").decimal_separator
        ','
        >>> RecipeSettings(language="en").decimal_separator
        '.'

    The strings are resolved when the settings are built, so a new language
    needs a new settings object; ``decimal_separator`` follows ``language``
    whenever it is read. Every string can still be overridden by hand, which
    wins over the language.

    Attributes:
        ignore_section_depth: Render every section at the same level.
        language: ISO 639 language code, optionally with a region
            (``de``, ``de_DE``, ``pt-BR``). Unknown languages keep English
            words and the "." decimal separator, as the grammar writes them.
        ingredients_heading: Heading of the ingredients list.
        equipment_heading: Heading of the cookware list.
        instructions_heading: Heading of the steps.
        optional_marker: Marker appended to an optional ingredient or
            cookware, parentheses included.
        default_title: Title used when a recipe has none.
        image_alt_template: HTML alt text for the recipe image, ``{title}``
            is replaced by the title.
    """

    ignore_section_depth: bool = True
    language: str = "en"
    ingredients_heading: str | None = None
    equipment_heading: str | None = None
    instructions_heading: str | None = None
    optional_marker: str | None = None
    default_title: str | None = None
    image_alt_template: str | None = None

    def __post_init__(self) -> None:
        """Fill the words of the language, keeping what was given by hand."""
        strings = _LANGUAGE_STRINGS.get(_language_code(self.language), {})
        for key, english in _ENGLISH.items():
            if getattr(self, key) is None:
                setattr(self, key, strings.get(key, english))

    @property
    def decimal_separator(self) -> str:
        """The decimal separator this language writes numbers with."""
        return _DECIMAL_SEPARATOR.get(_language_code(self.language), ".")

    def collection_title(self, language: str | None = None) -> str:
        """Title for a LaTeX document holding several recipes.

        Examples:
            >>> RecipeSettings().collection_title()
            'Recipe Collection'
            >>> RecipeSettings().collection_title("de")
            'Rezeptsammlung'
        """
        code = _language_code(language or self.language)
        strings = _LANGUAGE_STRINGS.get(code, {})
        return strings.get("collection_title", _ENGLISH["collection_title"])
