"""The data a recipe is made of: ingredients, cookware, timers, comments,
notes and sections."""

from dataclasses import dataclass

from pycooklang.quantity import _format_quantity
from pycooklang.settings import _DEFAULT_OPTIONAL_MARKER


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
