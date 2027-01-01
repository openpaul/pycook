"""
Cooklang parser for recipe markup language.

This module provides a comprehensive parser for the Cooklang recipe markup language,
which allows writing recipes in a structured text format with ingredients, cookware,
timers, and cooking instructions.

The parser converts Cooklang markup into structured Python objects and can export
to various formats including Markdown, HTML, and plain text.

Main Components:
    CooklangParser: Primary parser class for converting text to Recipe objects
    Recipe: Complete recipe representation with ingredients, steps, and metadata
    Step: Individual cooking step with tokens for different recipe elements
    Token classes: Specialized tokens for ingredients, cookware, timers, etc.
    Data classes: Ingredient, Cookware, Timer for structured recipe data

Examples:
    >>> parser = CooklangParser()
    >>> recipe_text = '''
    ... ---
    ... title: Simple Pasta
    ... ---
    ...
    ... Boil @water{1%L} in a #pot{}.
    ... Add @pasta{200%g} and cook for ~{10%min}.
    ... '''
    >>> recipe = parser.parse(recipe_text)
    >>> recipe.title
    'Simple Pasta'
    >>> len(recipe.ingredients)
    2
    >>> recipe.ingredients[0].name
    'water'
    >>> recipe.to_markdown()  # doctest: +SKIP
    '# Simple Pasta\\n\\n## Ingredients...'

    Reading from file:
    >>> from pathlib import Path
    >>> recipe = read_cook("recipe.cook")  # doctest: +SKIP
    >>> print(recipe.title)  # doctest: +SKIP
"""

import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml


def _inline_markdown_to_html(text: str) -> str:
    """Render inline markdown (**bold**, *italic*, `code`, [link](url)) to HTML."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"`([^`]+?)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+?)\]\(([^)\s]+?)\)", r'<a href="\2">\1</a>', text)
    return text


def _inline_markdown_to_plain(text: str) -> str:
    """Strip inline markdown markers, keeping the text."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"\1", text)
    text = re.sub(r"`([^`]+?)`", r"\1", text)
    text = re.sub(r"\[([^\]]+?)\]\([^)]+?\)", r"\1", text)
    return text


def _parse_front_matter(content: str) -> dict:
    """Parse the YAML front matter into a mapping.

    YAML reads ``cooking time    :30 mins`` as one scalar, because a mapping
    key needs a colon followed by a space or the end of the line, but the spec
    treats the white space before the colon as insignificant and calls the key
    ``cooking time``. So when YAML does not give a mapping, fall back to
    splitting each line at its first colon. A front matter that is not a
    mapping at all must not crash the parser, hence the empty dict.

    Examples:
        >>> _parse_front_matter("title: Soup")
        {'title': 'Soup'}
        >>> _parse_front_matter("cooking time    :30 mins")
        {'cooking time': '30 mins'}
        >>> _parse_front_matter("just a line")
        {}
    """
    try:
        metadata = yaml.safe_load(content)
    except yaml.YAMLError:
        metadata = None
    if isinstance(metadata, dict):
        return metadata

    # Fall back to the lenient reading of "key : value" lines.
    metadata = {}
    for line in content.splitlines():
        if not line.strip() or line.lstrip().startswith("-"):
            continue
        key, sep, value = line.partition(":")
        if not sep or not key.strip():
            continue
        metadata[key.strip()] = value.strip()
    return metadata


def _normalise_input(text: str) -> str:
    """Normalise recipe text before it is matched.

    Composes characters into NFC and drops a leading byte order mark.

    Examples:
        >>> _normalise_input("\\ufeff---\\ntitle: Soup\\n---")
        '---\\ntitle: Soup\\n---'
        >>> import unicodedata
        >>> _normalise_input(unicodedata.normalize("NFD", "crème")) == "crème"
        True
    """
    return unicodedata.normalize("NFC", text.lstrip("\ufeff"))


def _replace_special_chars(text: str) -> str:
    special_chars = {
        "&deg;": "°",
    }
    for key, value in special_chars.items():
        text = text.replace(key, value)
    return text


def _inline_markdown_to_latex(text: str) -> str:
    """Render inline markdown to LaTeX."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"\\textit{\1}", text)
    text = re.sub(r"`([^`]+?)`", r"\\texttt{\1}", text)
    text = re.sub(r"\[([^\]]+?)\]\([^)]+?\)", r"\1", text)
    return text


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


def _format_quantity(value: float | str, decimal_separator: str) -> str:
    """Render a quantity the way the recipe language writes numbers.

    Text quantities are already written the reader's way and pass through.

    Examples:
        >>> _format_quantity(2, ".")
        '2'
        >>> _format_quantity(1.5, ",")
        '1,5'
        >>> _format_quantity("1/2", ",")
        '1/2'
    """
    text = str(value)
    if decimal_separator != "." and isinstance(value, float):
        text = text.replace(".", decimal_separator)
    return text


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


@dataclass
class Ingredient:
    """Represents a recipe ingredient with optional quantity, unit, and preparation.

    This class encapsulates all information about a recipe ingredient including
    its name, amount, measurement unit, and any preparation instructions.

    Attributes:
        name: The ingredient name (e.g., "flour", "chicken breast")
        quantity: Amount of ingredient (int, float, or string like "1/2")
        unit: Unit of measurement (e.g., "g", "cups", "tbsp")
        preparation: Preparation method (e.g., "diced", "chopped", "room temperature")
        optional: True if the ingredient was marked with @? (optional ingredient)

    Examples:
        >>> ingredient = Ingredient("flour", 200, "g")
        >>> str(ingredient)
        '200 g flour'

        >>> ingredient = Ingredient("onion", 1, preparation="diced")
        >>> str(ingredient)
        '1 onion (diced)'

        >>> ingredient = Ingredient("salt")
        >>> str(ingredient)
        'salt'

        >>> ingredient = Ingredient("chilli flakes", 1, "pinch", optional=True)
        >>> str(ingredient)
        '1 pinch chilli flakes (optional)'
    """

    name: str
    quantity: int | float | str | None = None
    unit: str | None = None
    preparation: str | None = None
    optional: bool = False
    # How this ingredient's language writes decimals; set when parsing.
    decimal_separator: str = "."

    def __str__(self) -> str:
        return self.describe()

    def describe(
        self,
        optional_marker: str = _DEFAULT_OPTIONAL_MARKER,
        decimal_separator: str | None = None,
    ) -> str:
        """Render the ingredient as one line of text.

        Args:
            optional_marker: Marker appended to an optional ingredient.
            decimal_separator: Separator this language writes decimals with.

        Examples:
            >>> Ingredient("chilli flakes", 1, "pinch", optional=True).describe(
            ...     "(freiwillig)"
            ... )
            '1 pinch chilli flakes (freiwillig)'
            >>> Ingredient("sahne", 1.5, "l").describe(decimal_separator=",")
            '1,5 l sahne'
        """
        if decimal_separator is None:
            decimal_separator = self.decimal_separator
        result = self.name
        if self.quantity:
            quantity = _format_quantity(self.quantity, decimal_separator)
            result = f"{quantity} {self.unit or ''} {result}".strip()
        if self.preparation:
            result += f" ({self.preparation})"
        result = result.replace("  ", " ")
        if self.optional:
            result += f" {optional_marker}"
        return result

    def to_latex(self, decimal_separator: str = "."):
        """
        Convert to LaTeX ingredient format.
        """
        quantity = (
            _format_quantity(self.quantity, decimal_separator) if self.quantity else ""
        )
        if not self.quantity:
            return f"\\ingredient[]{{{self.unit or ''}}}{{{self.name}}}"
        else:
            return f"\\ingredient[{quantity}]{{{self.unit or ''}}}{{{self.name}}}"

    def to_html(
        self,
        table: bool = True,
        optional_marker: str = _DEFAULT_OPTIONAL_MARKER,
        decimal_separator: str = ".",
    ):
        optional = f" {optional_marker}" if self.optional else ""
        quantity = (
            _format_quantity(self.quantity, decimal_separator) if self.quantity else ""
        )
        if table:
            prep = f" ({self.preparation})" if self.preparation else ""
            return f"<tr><td>{quantity}</td><td>{self.unit or ''}</td><td>{self.name}{prep}{optional}</td></tr>"
        else:
            prep = f" <em>({self.preparation})</em>" if self.preparation else ""
            qty = f"{quantity} " if self.quantity else ""
            unit = f"{self.unit or ''} " if self.unit else ""
            return f"{qty}{unit}{self.name}{prep}{optional}".strip()

    @property
    def is_reference(self) -> bool:
        """True if this ingredient references another recipe.

        References use a path-like name, e.g. ``@./sauces/Hollandaise{}``.
        """
        return self.name.startswith(".") or self.name.startswith("/")

    @property
    def reference_path(self) -> str | None:
        """Recipe path of a referenced ingredient without the leading ``./``.

        E.g. ``./Dough/Pizza Dough`` -> ``Dough/Pizza Dough``.

        Returns:
            The relative recipe path, or None for regular ingredients.
        """
        if not self.is_reference:
            return None
        path = self.name
        path = path.removeprefix(".")
        path = path.lstrip("/\\").strip()
        return path or None


@dataclass
class Cookware:
    """Represents cookware or equipment needed for the recipe.

    This class encapsulates information about cooking equipment including
    the item name and optional quantity.

    Attributes:
        name: The cookware name (e.g., "pot", "mixing bowl", "baking sheet")
        quantity: Number of items needed (e.g., 2, "large")
        optional: True if the cookware was marked with #? (optional cookware)

    Examples:
        >>> cookware = Cookware("pot")
        >>> str(cookware)
        'pot'

        >>> cookware = Cookware("mixing bowl", 2)
        >>> str(cookware)
        '2 mixing bowl'

        >>> cookware = Cookware("splatter guard", optional=True)
        >>> str(cookware)
        'splatter guard (optional)'
    """

    name: str
    quantity: int | str | None = None
    optional: bool = False

    def __str__(self) -> str:
        return self.describe()

    def describe(self, optional_marker: str = _DEFAULT_OPTIONAL_MARKER) -> str:
        """Render the cookware as one line of text.

        Args:
            optional_marker: Marker appended to optional cookware.

        Examples:
            >>> Cookware("splatter guard", optional=True).describe("(freiwillig)")
            'splatter guard (freiwillig)'
        """
        name = self.name + (f" {optional_marker}" if self.optional else "")
        if self.quantity:
            return f"{self.quantity} {name}"
        return name


@dataclass
class Timer:
    """Represents a cooking timer with duration and optional name.

    This class encapsulates timing information for cooking steps including
    duration, time unit, and optional descriptive name.

    Attributes:
        name: Optional timer description (e.g., "pasta cooking", "rest time")
        duration: Time duration (int, float, or string like "1.5")
        unit: Time unit (e.g., "min", "hours", "sec")

    Examples:
        >>> timer = Timer(duration=10, unit="min")
        >>> str(timer)
        '10 min'

        >>> timer = Timer(name="baking", duration=25, unit="min")
        >>> str(timer)
        '25 min'

        >>> timer = Timer()
        >>> str(timer)
        ''
    """

    name: str | None = None
    duration: int | float | str | None = None
    unit: str | None = None
    # How this timer's language writes decimals; set when parsing.
    decimal_separator: str = "."

    def __str__(self) -> str:
        return self.describe()

    def describe(self, decimal_separator: str | None = None) -> str:
        """Render the timer, with the separator this language writes decimals.

        Examples:
            >>> Timer(duration=1.5, unit="h").describe(",")
            '1,5 h'
        """
        if decimal_separator is None:
            decimal_separator = self.decimal_separator
        if self.duration:
            duration = _format_quantity(self.duration, decimal_separator)
            return f"{duration} {self.unit or ''}".strip()
        return ""


@dataclass
class Comment:
    """Represents a comment in the recipe.

    Comments provide additional context or notes that don't appear in the
    final recipe output. They can be inline (--) or block ([-...-]) format.

    Attributes:
        text: The comment content
        is_block: True for block comments ([-...-]), False for inline (--)

    Examples:
        >>> comment = Comment("This is a note", is_block=False)
        >>> comment.text
        'This is a note'

        >>> block_comment = Comment("Long explanation\\nwith multiple lines", is_block=True)
        >>> block_comment.is_block
        True
    """

    text: str
    is_block: bool = False


@dataclass
class Note:
    """Represents a recipe note (lines starting with >).

    Notes are special annotations that appear as blockquotes in formatted output,
    typically used for tips, warnings, or additional information.

    Attributes:
        text: The note content without the > prefix

    Examples:
        >>> note = Note("Preheat oven to 350°F before starting")
        >>> note.text
        'Preheat oven to 350°F before starting'
    """

    text: str


@dataclass
class Section:
    """Represents a recipe section header (lines with == markers).

    Sections organize recipes into logical groups with hierarchical levels
    based on the number of equals signs used.

    Attributes:
        title: The section title text
        level: Nesting level (1 for =, 2 for ==, etc.)

    Examples:
        >>> section = Section("Preparation", level=1)
        >>> section.title
        'Preparation'

        >>> subsection = Section("Making the dough", level=2)
        >>> subsection.level
        2
    """

    title: str
    level: int = 1


# Token-based approach to maintain position and context
@dataclass
class Token:
    text: str
    start_pos: int
    end_pos: int

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        """Convert to Markdown format.

        Returns:
            Markdown representation of the token.
        """
        return self.text

    def to_plain_text(self, settings: RecipeSettings | None = None) -> str:
        """Convert to plain text format.

        Returns:
            Plain text representation without markup.
        """
        return self.text

    def to_html(self, settings: RecipeSettings | None = None) -> str:
        """Convert to HTML format.

        Returns:
            HTML representation of the token.
        """
        return self.text

    def to_latex(self, settings: RecipeSettings | None = None) -> str:
        """Convert to LaTeX format.

        Returns:
            LaTeX representation of the token.
        """
        return self.text


@dataclass
class TextToken(Token):
    """Plain text token containing regular recipe instruction text.

    TextTokens represent portions of recipe text that don't contain
    special Cooklang markup (ingredients, cookware, timers, etc.).

    Examples:
        >>> token = TextToken("Heat oil in a", 0, 13)
        >>> token.to_plain_text()
        'Heat oil in a'
    """


@dataclass
class IngredientToken(Token):
    """Ingredient token that maintains original markup and parsed data.

    This token represents ingredient references in recipe text, preserving
    both the original Cooklang markup and the parsed ingredient information.

    Attributes:
        ingredient: Parsed Ingredient object with name, quantity, unit, etc.

    Examples:
        >>> ingredient = Ingredient("flour", 200, "g")
        >>> token = IngredientToken("@flour{200%g}", 0, 12, ingredient)
        >>> token.to_markdown()
        '**200 g flour**'
        >>> token.to_plain_text()
        '200 g flour'
    """

    ingredient: Ingredient

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        separator = (settings or RecipeSettings()).decimal_separator
        result = f"**{self.ingredient.name}**"
        if self.ingredient.quantity:
            quantity = _format_quantity(self.ingredient.quantity, separator)
            result = f"**{quantity} {self.ingredient.unit or ''} {self.ingredient.name}**".strip()
        if self.ingredient.preparation:
            result += f" *({self.ingredient.preparation})*"
        result = result.replace("  ", " ")
        if self.ingredient.optional:
            marker = (settings or RecipeSettings()).optional_marker
            result += f" *{marker}*"
        return result

    def to_plain_text(self, settings: RecipeSettings | None = None) -> str:
        settings = settings or RecipeSettings()
        return self.ingredient.describe(
            settings.optional_marker, settings.decimal_separator
        )

    def to_html(self, settings: RecipeSettings | None = None) -> str:
        separator = (settings or RecipeSettings()).decimal_separator
        result = f"<strong>{self.ingredient.name}</strong>"
        if self.ingredient.quantity:
            quantity = _format_quantity(self.ingredient.quantity, separator)
            result = f"<strong>{quantity} {self.ingredient.unit or ''} {self.ingredient.name}</strong>".strip()
        if self.ingredient.preparation:
            result += f" <em>({self.ingredient.preparation})</em>"
        if self.ingredient.optional:
            marker = (settings or RecipeSettings()).optional_marker
            result += f" <em>{marker}</em>"
        return result

    def to_latex(self, settings: RecipeSettings | None = None) -> str:
        separator = (settings or RecipeSettings()).decimal_separator
        text = ""
        if self.ingredient.quantity:
            quantity = _format_quantity(self.ingredient.quantity, separator)
            text += f"{quantity} {self.ingredient.unit or ''}"
            text = text.strip()
        text += f" {self.ingredient.name}"
        if self.ingredient.preparation:
            text += f" ({self.ingredient.preparation})"
        text = text.strip()
        return "\\textbf{" + text + "}"


@dataclass
class CookwareToken(Token):
    """Cookware token that maintains original markup and parsed data.

    This token represents cookware references in recipe text, preserving
    both the original Cooklang markup and the parsed cookware information.

    Attributes:
        cookware: Parsed Cookware object with name and optional quantity.

    Examples:
        >>> cookware = Cookware("pot", 1)
        >>> token = CookwareToken("#pot{}", 0, 6, cookware)
        >>> token.to_markdown()
        '*pot*'
        >>> token.to_html()
        '<em>1 pot</em>'
    """

    cookware: Cookware

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        result = f"*{self.cookware.name}*"
        if self.cookware.optional:
            marker = (settings or RecipeSettings()).optional_marker
            result += f" *{marker}*"
        return result

    def to_plain_text(self, settings: RecipeSettings | None = None) -> str:
        marker = (settings or RecipeSettings()).optional_marker
        return self.cookware.describe(marker)

    def to_html(self, settings: RecipeSettings | None = None) -> str:
        if self.cookware.quantity:
            result = f"<em>{self.cookware.quantity} {self.cookware.name}</em>"
        else:
            result = f"<em>{self.cookware.name}</em>"
        if self.cookware.optional:
            marker = (settings or RecipeSettings()).optional_marker
            result += f" {marker}"
        return result

    def to_latex(self, settings: RecipeSettings | None = None) -> str:
        if self.cookware.quantity:
            return f"\\textit{{{self.cookware.quantity} {self.cookware.name}}}"
        return f"\\textit{{{self.cookware.name}}}"


@dataclass
class TimerToken(Token):
    """Timer token that maintains original markup and parsed data.

    This token represents timer references in recipe text, preserving
    both the original Cooklang markup and the parsed timer information.

    Attributes:
        timer: Parsed Timer object with duration, unit, and optional name.

    Examples:
        >>> timer = Timer(duration=10, unit="min")
        >>> token = TimerToken("~{10%min}", 0, 9, timer)
        >>> token.to_markdown()
        '**10 min**'
        >>> token.to_plain_text()
        '10 min'
    """

    timer: Timer

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        separator = (settings or RecipeSettings()).decimal_separator
        return f"**{self.timer.describe(separator)}**"

    def to_plain_text(self, settings: RecipeSettings | None = None) -> str:
        separator = (settings or RecipeSettings()).decimal_separator
        return self.timer.describe(separator)

    def to_html(self, settings: RecipeSettings | None = None) -> str:
        separator = (settings or RecipeSettings()).decimal_separator
        rendered = self.timer.describe(separator)
        return f"<em>{rendered}</em>" if rendered else ""

    def to_latex(self, settings: RecipeSettings | None = None) -> str:
        separator = (settings or RecipeSettings()).decimal_separator
        return f"\\textbf{{{self.timer.describe(separator)}}}".strip()


@dataclass
class CommentToken(Token):
    """Comment token that maintains original markup and parsed data.

    This token represents comment text in recipes, which can be either
    inline (--) or block ([-...-]) format.

    Attributes:
        comment: Parsed Comment object with text and block flag.

    Examples:
        >>> comment = Comment("This is a tip", is_block=False)
        >>> token = CommentToken("-- This is a tip", 0, 16, comment)
        >>> token.to_markdown()
        '*(This is a tip)*'
        >>> token.to_plain_text()
        ''
    """

    comment: Comment

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        if self.comment.is_block:
            return f"<!-- {self.comment.text} -->"
        return f"*({self.comment.text})*"

    def to_plain_text(self, settings: RecipeSettings | None = None) -> str:
        return ""  # Comments don't appear in plain text

    def to_html(self, settings: RecipeSettings | None = None) -> str:
        if self.comment.is_block:
            return f"<!-- {self.comment.text} -->"
        return f"<em>({self.comment.text})</em>"

    def to_latex(self, settings: RecipeSettings | None = None) -> str:
        if self.comment.is_block:
            text = self.comment.text.replace("\n", " ")
            return f"% {text}"
        return f"\\textit{{{self.comment.text}}}"


@dataclass
class NoteToken(Token):
    """Note token that maintains original markup and parsed data.

    This token represents note text (lines starting with >) which appear
    as blockquotes in formatted output.

    Attributes:
        note: Parsed Note object containing the note text.

    Examples:
        >>> note = Note("Preheat oven first")
        >>> token = NoteToken("> Preheat oven first", 0, 19, note)
        >>> token.to_markdown()
        '> Preheat oven first'
        >>> token.to_html()
        '<blockquote>Preheat oven first</blockquote>'
    """

    note: Note

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        return f"> {self.note.text}"

    def to_plain_text(self, settings: RecipeSettings | None = None) -> str:
        return self.note.text

    def to_html(self, settings: RecipeSettings | None = None) -> str:
        return f"<blockquote>{self.note.text}</blockquote>"

    def to_latex(self, settings: RecipeSettings | None = None) -> str:
        return f"\\begin{{quote}}\n{self.note.text}\n\\end{{quote}}"


@dataclass
class Step:
    """Represents a cooking step as a sequence of tokens.

    A Step contains the parsed tokens that make up a single recipe instruction,
    preserving the original text structure while providing access to structured
    data like ingredients, cookware, and timers.

    Attributes:
        tokens: List of Token objects that make up this step
        section: Optional Section this step belongs to

    Examples:
        >>> tokens = [
        ...     TextToken("Heat ", 0, 5),
        ...     IngredientToken("@oil{2%tbsp}", 5, 16, Ingredient("oil", 2, "tbsp")),
        ...     TextToken(" in a ", 16, 22),
        ...     CookwareToken("#pan{}", 22, 28, Cookware("pan"))
        ... ]
        >>> step = Step(tokens)  # doctest: +SKIP
        >>> step.text  # doctest: +SKIP
        'Heat @oil{2%tbsp} in a #pan{}'
        >>> len(step.ingredients)  # doctest: +SKIP
        1
    """

    tokens: list[Token] = field(default_factory=list)
    section: Section | None = None
    settings: RecipeSettings = field(default_factory=RecipeSettings)

    @property
    def text(self) -> str:
        """Get the original text by joining all token texts.

        Returns:
            Complete original text of the step.
        """
        return "".join(token.text for token in self.tokens)

    @property
    def ingredients(self) -> list[Ingredient]:
        """Get all ingredients referenced in this step.

        Returns:
            List of Ingredient objects found in this step's tokens.
        """
        return [
            token.ingredient
            for token in self.tokens
            if isinstance(token, IngredientToken)
        ]

    @property
    def cookware(self) -> list[Cookware]:
        """Get all cookware referenced in this step.

        Returns:
            List of Cookware objects found in this step's tokens.
        """
        return [
            token.cookware for token in self.tokens if isinstance(token, CookwareToken)
        ]

    @property
    def timers(self) -> list[Timer]:
        """Get all timers referenced in this step.

        Returns:
            List of Timer objects found in this step's tokens.
        """
        return [token.timer for token in self.tokens if isinstance(token, TimerToken)]

    @property
    def comments(self) -> list[Comment]:
        """Get all comments in this step.

        Returns:
            List of Comment objects found in this step's tokens.
        """
        return [
            token.comment for token in self.tokens if isinstance(token, CommentToken)
        ]

    def to_markdown(self) -> str:
        """Convert to Markdown format.

        Returns:
            Step as Markdown text with formatting.
        """
        return "".join(token.to_markdown(self.settings) for token in self.tokens)

    def to_plain_text(self) -> str:
        """Convert to plain text format.

        Returns:
            Step as plain text without markup.
        """
        if self.is_comment:
            return ""
        return _inline_markdown_to_plain(
            "".join(token.to_plain_text(self.settings) for token in self.tokens)
        )

    def to_html(self) -> str:
        """Convert to HTML format.

        Returns:
            Step as HTML text.
        """
        return _inline_markdown_to_html(
            "".join(token.to_html(self.settings) for token in self.tokens)
        )

    def to_latex(self) -> str:
        """Convert to LaTeX format.

        Returns:
            Step as LaTeX text.
        """
        text = []
        for ingredient in self.ingredients:
            text.append(ingredient.to_latex(self.settings.decimal_separator))
            text.append("\n")
        tokens = "".join(token.to_latex(self.settings) for token in self.tokens)
        tokens = _replace_special_chars(tokens)
        tokens = _inline_markdown_to_latex(tokens)
        text.append(tokens)
        # add a white space after each step
        text.append("\n\n\\vspace{1em}\n")
        return "".join(text) + "\n\n"

    @property
    def is_comment(self) -> bool:
        """Check if this step is a comment.

        Returns:
            True if the step contains only comments and whitespace.
        """
        return all(
            isinstance(token, CommentToken)
            or (isinstance(token, TextToken) and not token.text.strip())
            for token in self.tokens
        )


@dataclass
class Recipe:
    """Complete parsed recipe with all components and metadata.

    The Recipe class represents a fully parsed Cooklang recipe including
    title, metadata, cooking steps, and organizational sections. It provides
    methods for extracting ingredients and cookware lists, and converting
    to various output formats.

    It is the class returned by the parser.

    Attributes:
        title: Recipe title (from metadata or inferred from filename)
        metadata: Dictionary of recipe metadata from YAML front matter
        steps: List of Step objects containing the recipe instructions
        sections: List of Section objects for recipe organization

    Examples:
        >>> recipe = Recipe(title="Simple Pasta")
        >>> recipe.title
        'Simple Pasta'
    """

    title: str | None = None
    metadata: dict = field(default_factory=dict)
    steps: list[Step] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    settings: RecipeSettings = field(default_factory=RecipeSettings)

    @property
    def ingredients(self) -> list[Ingredient]:
        """Get all unique ingredients from all recipe steps.

        Collects ingredients from all steps and removes duplicates while
        preserving order of first occurrence. Optionality belongs to each
        occurrence, so required and optional uses of the same ingredient
        are kept as separate entries.

        Returns:
            List of unique Ingredient objects used in the recipe.
        """
        all_ingredients = []
        for step in self.steps:
            all_ingredients.extend(step.ingredients)
        return self._deduplicate_ingredients(all_ingredients)

    @property
    def references(self) -> list[Ingredient]:
        """Get all unique references to other recipes.

        Recipes can be composed by referencing each other, e.g.
        ``@./sauces/Hollandaise{}``. Deduplicated like :attr:`ingredients`.

        Returns:
            List of unique reference Ingredients used in the recipe.
        """
        return [
            ingredient for ingredient in self.ingredients if ingredient.is_reference
        ]

    @property
    def cookware(self) -> list[Cookware]:
        """Get all unique cookware from all recipe steps.

        Collects cookware from all steps and removes duplicates while
        preserving order of first occurrence.

        Returns:
            List of unique Cookware objects used in the recipe.
        """
        all_cookware = []
        for step in self.steps:
            all_cookware.extend(step.cookware)
        return self._deduplicate_cookware(all_cookware)

    @property
    def timers(self) -> list[Timer]:
        """Get all unique timers from all recipe steps.

        Collects timers from all steps and removes duplicates while
        preserving order of first occurrence.

        Returns:
            List of unique Timer objects used in the recipe.
        """
        all_timers = []
        for step in self.steps:
            all_timers.extend(step.timers)
        return self._deduplicate_timers(all_timers)

    def __len__(self) -> int:
        """Get the number of steps in the recipe.

        Returns:
            Number of Step objects in the recipe.
        """
        return len([step for step in self.steps if not step.is_comment])

    def __bool__(self) -> bool:
        return bool(
            self.steps
            or self.metadata
            or self.ingredients
            or self.cookware
            or self.sections
            or self.title
        )

    def to_markdown(
        self,
        include_ingredients: bool = True,
        include_cookware: bool = True,
        include_instructions: bool = True,
    ) -> str:
        """Convert recipe to Markdown format.

        Creates a formatted Markdown document with title, ingredients list,
        equipment list, and step-by-step instructions with proper formatting.

        Args:
            include_ingredients: Whether to include ingredients section
            include_cookware: Whether to include equipment section
            include_instructions: Whether to include instructions section

        Returns:
            Complete recipe as Markdown text.
        """
        result = []

        # Add title
        if self.title:
            result.append(f"# {self.title}")
            result.append("")

        # Add ingredients
        if self.ingredients and include_ingredients:
            result.append(f"## {self.settings.ingredients_heading}")
            result.append("")
            for ingredient in self.ingredients:
                result.append(
                    f"- {ingredient.describe(self.settings.optional_marker, self.settings.decimal_separator)}"
                )
            result.append("")

        # Add cookware
        if self.cookware and include_cookware:
            result.append(f"## {self.settings.equipment_heading}")
            result.append("")
            for cookware in self.cookware:
                result.append(f"- {cookware.describe(self.settings.optional_marker)}")
            result.append("")

        if self.sections or (self.steps and include_instructions):
            result.append(f"## {self.settings.instructions_heading}")
            result.append("")
        if self.steps and include_instructions:
            current_section = None
            current_section_index = -1
            for step in self.steps:
                if step.section and step.section != current_section:
                    # what if we have multiple sections with no steps
                    while (
                        current_section != step.section
                        and current_section_index + 1 < len(self.sections)
                    ):
                        current_section_index += 1
                        current_section = self.sections[current_section_index]
                        section_level = (
                            min(current_section.level + 2, 6)
                            if not self.settings.ignore_section_depth
                            else 3
                        )
                        result.append(f"{'#' * section_level} {current_section.title}")
                        result.append("")

                md = step.to_markdown().strip()
                if md:
                    result.append(md)
                    result.append("")
            # add any remaining sections with no steps
            while current_section_index + 1 < len(self.sections):
                current_section_index += 1
                current_section = self.sections[current_section_index]
                section_level = (
                    min(current_section.level + 2, 6)
                    if not self.settings.ignore_section_depth
                    else 3
                )
                result.append(f"{'#' * section_level} {current_section.title}")
                result.append("")

        return "\n".join(result).strip()

    def to_latex(self) -> str:
        """Convert recipe to LaTeX recipe format."""
        results = []
        title = (
            "\n\\begin{recipe}{"
            + (self.title or self.settings.default_title)
            + "}{}\n\n"
        )
        closing = "\\end{recipe}\n\\cleardoublepage\n\n"

        results.append(title)
        current_section = None
        current_section_index = -1
        section_level_latex = {
            1: "section",
            2: "subsection",
            3: "subsubsection",
        }
        for step in self.steps:
            if step.section and step.section != current_section:
                # what if we have multiple sections with no steps
                while (
                    current_section != step.section
                    and current_section_index + 1 < len(self.sections)
                ):
                    current_section_index += 1
                    current_section = self.sections[current_section_index]
                    section_level = (
                        min(current_section.level, 3)
                        if not self.settings.ignore_section_depth
                        else 1
                    )
                    results.append(
                        f"\\{section_level_latex[section_level]}{{{current_section.title}}}\n"
                    )
            results.append(step.to_latex())

        while current_section_index + 1 < len(self.sections):
            current_section_index += 1
            current_section = self.sections[current_section_index]
            section_level = (
                min(current_section.level, 3)
                if not self.settings.ignore_section_depth
                else 1
            )
            results.append(
                f"\\{section_level_latex[section_level]}{{{current_section.title}}}\n"
            )

        results.append(closing)
        return "".join(results)

    def to_html(self, image_path: Path | None = None) -> str:
        """Convert recipe to HTML format.

        Creates a formatted HTML document with title, optional image,
        ingredients list, equipment list, and instructions.

        Args:
            image_path: Optional path to recipe image to include

        Returns:
            Complete recipe as HTML text.
        """
        results = []

        # Add title
        if self.title:
            results.append(f"<h1>{self.title}</h1>")

        if self.metadata.get("image") or image_path:
            alt = self.settings.image_alt_template.format(
                title=self.title or self.settings.default_title
            )
            results.append(
                f'<img src="{self.metadata["image"] if not image_path else image_path}" alt="{alt}"/>'
            )

        # Add Ingredients
        if self.ingredients:
            results.append(f"<h2>{self.settings.ingredients_heading}</h2>")

            results.append("<table><tbody>")
            for ingredient in self.ingredients:
                results.append(
                    ingredient.to_html(
                        table=True,
                        optional_marker=self.settings.optional_marker,
                        decimal_separator=self.settings.decimal_separator,
                    )
                )
            results.append("</tbody></table>")

        # Add Cookware
        if self.cookware:
            results.append(f"<h2>{self.settings.equipment_heading}</h2>")
            results.append("<ul>")
            for cookware in self.cookware:
                results.append(f"<li>{cookware}</li>")
            results.append("</ul>")
        # Sections with no steps need to be shown
        current_section = None
        current_section_index = -1
        if self.sections or self.steps:
            results.append(f"<h2>{self.settings.instructions_heading}</h2>")
        # Add Instructions
        if self.steps:
            for step in self.steps:
                if step.section and step.section != current_section:
                    # what if we have multiple sections with no steps
                    while (
                        current_section != step.section
                        and current_section_index + 1 < len(self.sections)
                    ):
                        current_section_index += 1
                        current_section = self.sections[current_section_index]
                        section_level = (
                            min(current_section.level + 2, 6)
                            if not self.settings.ignore_section_depth
                            else 3
                        )
                        results.append(
                            f"<h{section_level}>{current_section.title}</h{section_level}>"
                        )

                results.append(f"<p>{step.to_html()}</p>")
        # add any remaining sections with no steps
        while current_section_index + 1 < len(self.sections):
            current_section_index += 1
            current_section = self.sections[current_section_index]
            section_level = (
                min(current_section.level + 2, 6)
                if not self.settings.ignore_section_depth
                else 3
            )
            results.append(
                f"<h{section_level}>{current_section.title}</h{section_level}>"
            )
        return "\n".join(results).strip()

    def to_text(self) -> str:
        """Convert recipe to plain text format.

        Creates a simple text version with title and step instructions
        without any markup or formatting.

        Returns:
            Recipe as plain text.
        """
        results = []
        if self.title:
            results.append(self.title)
            results.append("")

        for step in self.steps:
            results.append(step.to_plain_text())
            results.append("")

        return "\n".join(results).strip()

    def _deduplicate_ingredients(
        self, ingredients: list[Ingredient]
    ) -> list[Ingredient]:
        """Remove duplicate ingredients while preserving order.

        Args:
            ingredients: List of ingredients potentially containing duplicates

        Returns:
            List with duplicate ingredients removed, preserving first occurrence.
        """
        seen = set()
        result = []
        for ingredient in ingredients:
            key = (
                ingredient.name,
                ingredient.unit,
                ingredient.preparation,
                ingredient.quantity,
                ingredient.optional,
            )
            if key not in seen:
                seen.add(key)
                result.append(ingredient)
        return result

    def _deduplicate_cookware(self, cookware: list[Cookware]) -> list[Cookware]:
        """Remove duplicate cookware while preserving order.

        Args:
            cookware: List of cookware potentially containing duplicates

        Returns:
            List with duplicate cookware removed, preserving first occurrence.
        """
        seen = set()
        result = []
        for item in cookware:
            key = (item.name, item.optional)
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    def _deduplicate_timers(self, timers: list[Timer]) -> list[Timer]:
        """Remove duplicate timers while preserving order.

        Args:
            timers: List of timers potentially containing duplicates

        Returns:
            List with duplicate timers removed, preserving first occurrence.
        """
        seen = set()
        result = []
        for timer in timers:
            key = (timer.name, timer.duration, timer.unit)
            if key not in seen:
                seen.add(key)
                result.append(timer)
        return result


def _fullwidth(char: str) -> str:
    """Return the full-width form of an ASCII character.

    A CJK input method types the full-width block (U+FF01 to U+FF5E) instead
    of ASCII, and both forms mean the same piece of markup.

    Examples:
        >>> _fullwidth("@")
        '＠'
        >>> _fullwidth("~")
        '～'
    """
    return chr(ord(char) + 0xFEE0) if 0x21 <= ord(char) <= 0x7E else char


def _has_optional_marker(markup: str) -> bool:
    """Return True if the sigil of markup is followed by a "?" marker."""
    return len(markup) > 1 and markup[1] in "?？"


def _normalise_amount(text: str, decimal_separator: str = ".") -> str:
    """Normalise a quantity to the plain form the rest of the parser expects.

    The grammar defines a fixed marker, a range written with a hyphen or an en
    or em dash and optional spaces, and a quantity that may be text. A vulgar
    fraction is not a number to it, so it stays the text it is written as, and
    so does a decimal comma until a language that writes decimals with a comma
    says otherwise.

    Examples:
        >>> _normalise_amount("2 - 3")
        '2-3'
        >>> _normalise_amount("2–3")
        '2-3'
        >>> _normalise_amount("=1-2")
        '1-2'
        >>> _normalise_amount("1 1/2")
        '1 1/2'
        >>> _normalise_amount("1,5")
        '1,5'
        >>> _normalise_amount("1,5", decimal_separator=",")
        '1.5'
        >>> _normalise_amount("1.5", decimal_separator=",")
        '1.5'
        >>> _normalise_amount("½")
        '½'
    """
    text = text.strip()
    # "=" locks the quantity so it does not scale; the lock is not modelled
    text = text.removeprefix("=").strip()
    # An en or em dash is what phones and word processors type for a range
    text = text.replace("\u2013", "-").replace("\u2014", "-")
    text = re.sub(r"\s*-\s*", "-", text)
    # A language that writes decimals with a comma is read with one. The other
    # separator is left alone rather than guessed at: in German "1.5" groups
    # thousands, so reading it as 1.5 would be an invented number.
    if decimal_separator != ".":
        separator = re.escape(decimal_separator)
        if re.fullmatch(rf"\d+{separator}\d+", text):
            text = text.replace(decimal_separator, ".")
    return text


def _parse_number(value: str, fractions: bool = False) -> int | float | str:
    """Parse a string value into a number, handling fractions if enabled.

    Attempts to convert string values to appropriate numeric types (int or float).
    Can optionally handle fraction notation like "1/2".

    Args:
        value: String value to parse (e.g., "10", "1.5", "1/2")
        fractions: Whether to parse fractional values like "1/2"

    Returns:
        Parsed number as int, float, or original string if parsing fails.

    Examples:
        >>> _parse_number("10")
        10
        >>> _parse_number("1.5")
        1.5
        >>> _parse_number("1/2", fractions=True)
        0.5
        >>> _parse_number("invalid")
        'invalid'
    """
    try:
        if fractions and "/" in value:
            num, denom = value.split("/", 1)
            return float(num) / float(denom)
        return float(value) if "." in value else int(value)
    except (ValueError, TypeError):
        return value


class CooklangParser:
    """Self-contained parser for Cooklang recipe markup language.

    The CooklangParser class handles conversion of Cooklang markup text into
    structured Recipe objects. It recognizes ingredients (@), cookware (#),
    timers (~), comments (--), notes (>), and section headers (==).

    The parser maintains position information for all tokens, enabling
    round-trip conversion and format-specific rendering.

    Attributes:
        ingredient_pattern: Regex pattern for matching ingredient markup
        cookware_pattern: Regex pattern for matching cookware markup
        timer_pattern: Regex pattern for matching timer markup
        comment_inline_pattern: Regex pattern for inline comments
        comment_block_pattern: Regex pattern for block comments
        note_pattern: Regex pattern for note lines
        section_pattern: Regex pattern for section headers

    Examples:
        >>> parser = CooklangParser()
        >>> recipe_text = '''
        ... ---
        ... title: Simple Recipe
        ... ---
        ...
        ... Heat @oil{2%tbsp} in a #pan{}.
        ... Cook for ~{5%min}.
        ... '''
        >>> recipe = parser.parse(recipe_text)
        >>> recipe.title
        'Simple Recipe'
        >>> len(recipe.steps)
        1
        >>> recipe.ingredients[0].name
        'oil'
    """

    def __init__(
        self,
        ignore_section_depth: bool = True,
        settings: RecipeSettings | None = None,
    ):
        """Initialize parser and compile regex patterns.

        Args:
            ignore_section_depth: Render every section at the same level,
                used only when settings is not given.
            settings: Settings that control parsing and rendering, including
                the strings a renderer emits. Takes precedence over
                ignore_section_depth.
        """
        if settings is None:
            self.settings = RecipeSettings(ignore_section_depth=ignore_section_depth)
        else:
            self.settings = settings
        self._setup_regex()

    def _get_matching_regex(
        self,
        qualifier: str,
        required_name: bool = True,
        also_simple: bool = True,
        optional: bool = False,
    ) -> re.Pattern:
        """Build the regex matching one sigil (@, # or ~).

        Args:
            qualifier: The sigil starting the markup.
            required_name: Whether the braced form must carry a name
                (timers may have an empty name: ~{25%minutes}).
            also_simple: Whether the braced-less form (e.g. @salt) matches.
            optional: Whether a "?" may follow the sigil directly to mark
                the ingredient or cookware as optional. "@? thyme" is not
                matched, the marker must not be followed by a space.
        """
        # A CJK keyboard types the full-width signs (＠ ＃ ～ ｛ ｝ ％ （ ） ？);
        # both forms mean the same markup. This only adds markup, so an ASCII
        # document is still read exactly as the grammar says.
        sigil = "[" + re.escape(qualifier) + _fullwidth(qualifier) + "]"
        marker = r"(?:[?？](?=\S))?" if optional else ""
        # Combining marks from the combining diacritical marks, the extended
        # and supplement blocks, the Cyrillic/Arabic combining marks and the
        # half marks: accents without a precomposed form stay decomposed.
        combining = r"\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20f0\ufe20-\ufe2f"
        # The grammar is a rule, not a list of characters to allow:
        #   name start = character - white space - "{" - "@" - "#" - "~"
        #   name item  = name start | white space | line break
        # so a name holds apostrophes, ampersands, emoji and combining marks,
        # and may not begin with white space: "@ example{}" is plain text.
        # "?" is left out of the start so a stray optional marker is never
        # read as a name.
        name = r"[^\s{｛@＠#＃~～?？][^{｛@＠#＃~～]*"
        if not required_name:
            name = f"(?:{name})?"
        # What is inside the braces is free text, as the README promises:
        # everything before the "%" is the quantity and everything after it
        # is the unit, so "fl oz" and "°C" work as well as "克". A brace that
        # carries no "%" at all is a text quantity ("{to taste}", "{2-few}").
        amount = r"[^}｝%％]*"
        unit = r"[^}｝]*"
        # A preparation is free text as well: "finely-chopped", "cut into
        # 2-3 cm pieces", "zacht gekookt, fijngehakt", "d'oignon doux".
        preparation = r"[\w\s.,;:'’&+/\-–—" + combining + r"，、]+"

        regex_pattern = r"(?:"
        regex_pattern += sigil + marker + f"(?P<name>{name})"
        regex_pattern += "[{｛]" + f"(?P<amount>{amount})"
        regex_pattern += "(?:[%％]" + f"(?P<unit>{unit}))?"
        regex_pattern += "[}｝]"
        regex_pattern += "(?:[(（](?P<shorthand>" + preparation + ")[)）])?"
        regex_pattern += ")"
        if also_simple:
            regex_pattern += "|(?:"
            regex_pattern += sigil + marker + r"(?P<simple>\w+))"

        return re.compile(regex_pattern)

    def _setup_regex(self):
        self.ingredient_pattern = self._get_matching_regex(r"@", optional=True)
        self.cookware_pattern = self._get_matching_regex(r"#", optional=True)
        self.timer_pattern = self._get_matching_regex(
            r"~", required_name=False, also_simple=False
        )

        self.comment_inline_pattern = re.compile(r"--(.*)$", re.MULTILINE)
        self.comment_block_pattern = re.compile(r"\[-\s*(.*?)\s*-\]", re.DOTALL)
        self.note_pattern = re.compile(r"^>\s*(.*)$", re.MULTILINE)
        self.section_pattern = re.compile(r"^([=＝]+)\s*(.*?)\s*([=＝]*)$")

    def parse(self, text: str) -> Recipe:
        """Parse Cooklang text and return a Recipe object"""
        # Recipes are written in every script, so normalise before matching:
        # NFD input (macOS file systems, some editors and keyboards) keeps
        # accents as separate combining marks, which no character class
        # matches as a letter. A leading byte order mark (Notepad, spreadsheet
        # exports) would otherwise hide the YAML front matter.
        text = _normalise_input(text)

        recipe = Recipe()
        recipe.settings = self.settings  # Use parser settings

        # Extract and parse metadata (YAML front matter)
        text, recipe.metadata = self._parse_metadata(text)

        # A backslash at the end of a line forces a line break within the
        # step, it is replaced by the newline character
        text = re.sub(r"\\(\r?\n)", r"\1", text)

        # Set title from metadata if available
        recipe.title = recipe.metadata.get("title")

        # Split text into paragraphs (steps are separated by empty lines)
        paragraphs = self._split_into_paragraphs(text)

        current_section = None

        for paragraph in paragraphs:
            paragraph = paragraph.strip()
            if not paragraph:
                continue

            # Check for section headers
            section_match = self.section_pattern.match(paragraph)
            if section_match:
                level = len(section_match.group(1))
                title = section_match.group(2).strip()
                current_section = Section(title=title, level=level)
                recipe.sections.append(current_section)
                continue

            # Parse the paragraph as a step
            step = self._parse_step(paragraph)
            step.section = current_section
            recipe.steps.append(step)

        # Ingredients, cookware, and timers are now automatically available as properties
        return recipe

    def _parse_metadata(self, text: str) -> tuple[str, dict]:
        """Extract and parse YAML front matter - improved version"""
        lines = text.split("\n")
        # remove any leading empty lines
        while lines and not lines[0].strip():
            lines.pop(0)

        if lines and lines[0].strip() == "---":
            try:
                # Find the closing ---
                end_idx = None
                for i, line in enumerate(lines[1:], 1):
                    if line.strip() == "---":
                        end_idx = i
                        break

                if end_idx:
                    yaml_content = "\n".join(lines[1:end_idx])
                    metadata = _parse_front_matter(yaml_content)
                    remaining_text = "\n".join(lines[end_idx + 1 :]).strip()
                    return remaining_text, metadata
            except yaml.YAMLError:
                pass

        return text, {}

    def _split_into_paragraphs(self, text: str) -> list[str]:
        """Split text into paragraphs (separated by empty lines)"""
        # Split on double newlines or more
        paragraphs = re.split(r"\n\s*\n", text.strip())
        return [p.strip() for p in paragraphs if p.strip()]

    def _parse_step(self, text: str) -> Step:
        """Parse a single step into a sequence of tokens"""
        tokens = []
        position = 0

        # Find all matches for different token types
        all_matches = []

        # Find ingredients
        for match in self.ingredient_pattern.finditer(text):
            ingredient = self._create_ingredient_from_match(match)
            all_matches.append((match.start(), match.end(), ingredient, match.group(0)))

        # Find cookware
        for match in self.cookware_pattern.finditer(text):
            cookware = self._create_cookware_from_match(match)
            all_matches.append((match.start(), match.end(), cookware, match.group(0)))

        # Find timers
        for match in self.timer_pattern.finditer(text):
            timer = self._create_timer_from_match(match)
            all_matches.append((match.start(), match.end(), timer, match.group(0)))

        # Find notes
        for match in self.note_pattern.finditer(text):
            note = Note(text=match.group(1).strip())
            all_matches.append((match.start(), match.end(), note, match.group(0)))

        # Find inline comments
        for match in self.comment_inline_pattern.finditer(text):
            comment = Comment(text=match.group(1).strip(), is_block=False)
            all_matches.append((match.start(), match.end(), comment, match.group(0)))

        # Find block comments
        for match in self.comment_block_pattern.finditer(text):
            comment = Comment(text=match.group(1).strip(), is_block=True)
            all_matches.append((match.start(), match.end(), comment, match.group(0)))

        # Sort matches by position
        all_matches.sort(key=lambda x: x[0])

        # Build tokens, filling gaps with text tokens
        for start, end, data, original_text in all_matches:
            # The first match at a position wins: a comment swallows the
            # rest of its line (or block), so markup inside a comment is
            # left as plain text instead of being tokenized twice.
            if start < position:
                continue
            # Add text token for any gap before this match
            if position < start:
                gap_text = text[position:start]
                tokens.append(
                    TextToken(text=gap_text, start_pos=position, end_pos=start)
                )

            # Add the specific token
            if isinstance(data, Ingredient):
                tokens.append(
                    IngredientToken(
                        text=original_text,
                        start_pos=start,
                        end_pos=end,
                        ingredient=data,
                    )
                )
            elif isinstance(data, Cookware):
                tokens.append(
                    CookwareToken(
                        text=original_text, start_pos=start, end_pos=end, cookware=data
                    )
                )
            elif isinstance(data, Timer):
                tokens.append(
                    TimerToken(
                        text=original_text, start_pos=start, end_pos=end, timer=data
                    )
                )
            elif isinstance(data, Comment):
                tokens.append(
                    CommentToken(
                        text=original_text, start_pos=start, end_pos=end, comment=data
                    )
                )
            elif isinstance(data, Note):
                tokens.append(
                    NoteToken(
                        text=original_text, start_pos=start, end_pos=end, note=data
                    )
                )
            else:
                # keep ValueError: parse() documents and raises ValueError
                raise ValueError("Unknown data type in token parsing")  # noqa: TRY004
            position = end

        # Add any remaining text
        if position < len(text):
            remaining_text = text[position:]
            if remaining_text.strip():
                tokens.append(
                    TextToken(
                        text=remaining_text, start_pos=position, end_pos=len(text)
                    )
                )
        return Step(tokens=tokens, settings=self.settings)

    def _create_ingredient_from_match(self, match) -> Ingredient:
        """Create an Ingredient object from a regex match"""
        optional = _has_optional_marker(match.group(0))
        if match.group("simple"):
            return Ingredient(name=match.group("simple").strip(), optional=optional)

        name = match.group("name").strip()

        quantity_str = (
            _normalise_amount(match.group("amount"), self.settings.decimal_separator)
            if match.group("amount")
            else None
        )
        unit = (match.group("unit") or "").strip() or None
        # Handle both preparation syntaxes
        preparation = match.group("shorthand")
        quantity = None
        if quantity_str:
            quantity = _parse_number(quantity_str)

        return Ingredient(
            name=name,
            quantity=quantity,
            unit=unit,
            preparation=preparation,
            optional=optional,
            decimal_separator=self.settings.decimal_separator,
        )

    def _create_cookware_from_match(self, match) -> Cookware:
        """Create a Cookware object from a regex match"""
        optional = _has_optional_marker(match.group(0))
        if match.group("simple"):
            return Cookware(name=match.group("simple").strip(), optional=optional)
        name = match.group("name").strip()
        quantity = match.group("amount") if match.group("amount") else None
        return Cookware(name=name, quantity=quantity, optional=optional)

    def _create_timer_from_match(self, match) -> Timer:
        """Create a Timer object from a regex match"""
        name = match.group("name").strip() if match.group("name") else None
        duration_str = (
            _normalise_amount(match.group("amount"), self.settings.decimal_separator)
            if match.group("amount")
            else None
        )
        unit = (match.group("unit") or "").strip() or None

        duration = None
        if duration_str:
            duration = _parse_number(duration_str)

        return Timer(
            name=name,
            duration=duration,
            unit=unit,
            decimal_separator=self.settings.decimal_separator,
        )


def find_related_image(file_path: str | Path) -> Path | None:
    """
    Given a Cooklang file path, look for an image with the same base name
    and common image extensions in the same directory.

    Args:
        file_path: Path to the Cooklang file
    Returns:
        Path to the related image if found, else None
    """
    if isinstance(file_path, str):
        file_path = Path(file_path)

    image_extensions = [".webp", ".jpg", ".jpeg", ".png", ".bmp", ".gif", ".heic"]
    base_name = file_path.stem
    directory = file_path.parent

    for ext in image_extensions:
        candidate = directory / f"{base_name}{ext}"
        if candidate.exists():
            return candidate

    return None


def read_cook(
    file_path: str | Path, infer_title: bool = True, search_image: bool = True
) -> Recipe:
    """
    Read a Cooklang file and parse it into a Recipe object

    Args:
        file_path: Path to the Cooklang file
        infer_title: If True, infer title from filename if not in metadata
    Returns:
        Recipe object parsed from the file
    """
    if isinstance(file_path, str):
        file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"Cooklang not found: {file_path}")

    # utf-8-sig reads plain UTF-8 as well and drops a byte order mark
    text = file_path.read_text(encoding="utf-8-sig")
    parser = CooklangParser()
    try:
        recipe = parser.parse(text)
    except Exception as e:  # noqa: BLE001 - wrap any failure into the documented ValueError API
        raise ValueError(f"Error parsing Cooklang file: {e}")

    if infer_title and not recipe.title:
        # Keep the spelling of the file name. str.title() capitalises every
        # word, so it would turn "poulet à l'ail" into "Poulet À L'Ail" and
        # "dashi-パック" into "Dashi パック"; only the underscore reads as a
        # space, and only the first letter is capitalised.
        title = file_path.stem.replace("_", " ")
        recipe.title = title[:1].upper() + title[1:]

    if search_image:
        image_path = find_related_image(file_path)
        if image_path:
            recipe.metadata["image"] = str(image_path)

    return recipe


def _load_tex_assets() -> list[str]:
    folder_path = Path(os.path.dirname(__file__)) / "assets"
    all_tex_files = list(folder_path.glob("*.tex"))
    all_tex_files.sort()
    text_contens = []
    for tex_file in all_tex_files:
        with open(tex_file, encoding="utf-8") as f:
            text_contens.append(f.read())
    return text_contens


def latex_document(
    recipes: Path | list[Recipe],
    title: str | None = None,
    language: str = "en",
) -> str:
    """Generate a complete LaTeX document for one or more recipes.

    Args:
        recipes: Path to a file or folder or a list of Recipe objects
        title: Document title, in the language of the recipes. Defaults to the
            title of that language ("Recipe Collection", "Rezeptsammlung", ...)
        language: ISO 639 language code for the default title
    Returns:
        Complete LaTeX document as a string
    """
    if isinstance(recipes, Path):
        if recipes.is_file():
            recipes = [read_cook(recipes)]
        elif recipes.is_dir():
            recipes = [
                read_cook(p) for p in sorted(recipes.glob("*.cook")) if p.is_file()
            ]
        else:
            raise ValueError("Provided path is neither a file nor a directory")
    elif not isinstance(recipes, list) or not all(
        isinstance(r, Recipe) for r in recipes
    ):
        raise ValueError("recipes must be a Path or a list of Recipe objects")

    latex_assets = _load_tex_assets()
    if len(latex_assets) < 3:
        raise ValueError("Could not load LaTeX assets")
    document = []
    for asset in latex_assets:
        if asset.strip() == "%% RECIPE":
            for recipe in recipes:
                document.append(recipe.to_latex())
        else:
            document.append(asset)
        document.append("\n")
    # The title of the collection is not one person's, and it is written in
    # the language of the recipes rather than the language of the asset.
    title = title or RecipeSettings(language=language).collection_title()
    return re.sub(
        r"\\title\{[^}]*\}",
        lambda _: "\\title{" + title + "}",
        "".join(document),
        count=1,
    )
