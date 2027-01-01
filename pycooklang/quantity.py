"""Reading and writing the amount inside the braces."""

import re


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
