"""A step as a sequence of typed tokens, which carry the positions the
markup was found at and know how to render themselves."""

from dataclasses import dataclass, field

from pycooklang.markup import (
    _html_comment,
    _inline_markdown_to_html,
    _inline_markdown_to_latex,
    _inline_markdown_to_plain,
    _replace_special_chars,
)
from pycooklang.models import Comment, Cookware, Ingredient, Note, Section, Timer
from pycooklang.quantity import _format_quantity
from pycooklang.settings import RecipeSettings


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
        '*1 pot*'
        >>> token.to_html()
        '<em>1 pot</em>'
    """

    cookware: Cookware

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        if self.cookware.quantity is not None and self.cookware.quantity != "":
            result = f"*{self.cookware.quantity} {self.cookware.name}*"
        else:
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

    The spec is explicit that a comment is not part of the text: "The
    comments are removed, and the rest is parsed after that." So no renderer
    shows one. It is kept as the source of the page, in a form that is
    invisible in each format, and stays available as data on the step.

    Attributes:
        comment: Parsed Comment object with text and block flag.

    Examples:
        >>> comment = Comment("This is a tip", is_block=False)
        >>> token = CommentToken("-- This is a tip", 0, 16, comment)
        >>> token.to_markdown()
        '<!-- This is a tip -->'
        >>> token.to_plain_text()
        ''
        >>> token.to_latex()
        '% This is a tip\\n'
    """

    comment: Comment

    def to_markdown(self, settings: RecipeSettings | None = None) -> str:
        return _html_comment(self.comment.text)

    def to_plain_text(self, settings: RecipeSettings | None = None) -> str:
        return ""  # Comments don't appear in plain text

    def to_html(self, settings: RecipeSettings | None = None) -> str:
        return _html_comment(self.comment.text)

    def to_latex(self, settings: RecipeSettings | None = None) -> str:
        # "%" comments out the rest of its line, and eats the line break after
        # it, so the text that follows goes on where the comment left off.
        return f"% {' '.join(self.comment.text.split())}\n"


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

    @property
    def notes(self) -> list[Note]:
        """Get the notes this step holds, one per note paragraph.

        A note is the part of the recipe written for the reader, unlike a
        comment: consecutive ">" lines make one note and are joined, so a
        paragraph of them yields a single Note.

        Returns:
            List of Note objects found in this step's tokens.
        """
        return [token.note for token in self.tokens if isinstance(token, NoteToken)]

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
