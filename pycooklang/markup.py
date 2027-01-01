"""Cooklang markup helpers: inline formatting, input normalisation and the
full-width signs a CJK keyboard types."""

import re
import unicodedata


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


def _inline_markdown_to_latex(text: str) -> str:
    """Render inline markdown to LaTeX."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"\\textit{\1}", text)
    text = re.sub(r"`([^`]+?)`", r"\\texttt{\1}", text)
    text = re.sub(r"\[([^\]]+?)\]\([^)]+?\)", r"\1", text)
    return text


def _replace_special_chars(text: str) -> str:
    special_chars = {
        "&deg;": "°",
    }
    for key, value in special_chars.items():
        text = text.replace(key, value)
    return text


def _html_comment(text: str) -> str:
    """Wrap a comment in an HTML comment that cannot end before its end.

    A comment is not part of the recipe text, so no renderer may show it. The
    text is kept as the source of the page instead, where "<!-- -->" is
    invisible. A "-->" inside the text would close the comment early and leak
    the rest into the page, so both sequences that end one are escaped.

    Examples:
        >>> _html_comment("TODO use litres")
        '<!-- TODO use litres -->'
        >>> _html_comment("wait --> see")
        '<!-- wait --&gt; see -->'
    """
    text = " ".join(text.split())  # a comment stays on one line
    text = text.replace("--!>", "--&gt;").replace("-->", "--&gt;")
    return f"<!-- {text} -->"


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
