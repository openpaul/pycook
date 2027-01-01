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
from pathlib import Path

import yaml

from pycooklang.markup import _fullwidth, _normalise_input
from pycooklang.models import Comment, Cookware, Ingredient, Note, Section, Timer
from pycooklang.quantity import _normalise_amount, _parse_number
from pycooklang.recipe import Recipe
from pycooklang.settings import RecipeSettings
from pycooklang.tokens import (
    CommentToken,
    CookwareToken,
    IngredientToken,
    NoteToken,
    Step,
    TextToken,
    TimerToken,
)

__all__ = [
    "Comment",
    "CommentToken",
    "CooklangParser",
    "Cookware",
    "CookwareToken",
    "Ingredient",
    "IngredientToken",
    "Note",
    "NoteToken",
    "Recipe",
    "RecipeSettings",
    "Section",
    "Step",
    "TextToken",
    "Timer",
    "TimerToken",
    "find_related_image",
    "latex_document",
    "read_cook",
]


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


def _has_optional_marker(markup: str) -> bool:
    """Return True if the sigil of markup is followed by a "?" marker."""
    return len(markup) > 1 and markup[1] in "?？"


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
        with_preparation: bool = True,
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
            with_preparation: Whether a "(...)" may follow the braces. The
                grammar gives a preparation to ingredients only, so after
                cookware or a timer the parentheses are plain step text.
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
        if with_preparation:
            regex_pattern += "(?:[(（](?P<shorthand>" + preparation + ")[)）])?"
        regex_pattern += ")"
        if also_simple:
            regex_pattern += "|(?:"
            regex_pattern += sigil + marker + r"(?P<simple>\w+))"

        return re.compile(regex_pattern)

    def _setup_regex(self):
        # Only an ingredient takes a preparation: the grammar adds the rule to
        # "one word ingredient" and "multiword ingredient" alone, so "(...)"
        # after cookware or timer braces stays plain step text. cooklang-rs
        # reads it as a note on any component, the grammar does not.
        self.ingredient_pattern = self._get_matching_regex(r"@", optional=True)
        self.cookware_pattern = self._get_matching_regex(
            r"#", optional=True, with_preparation=False
        )
        self.timer_pattern = self._get_matching_regex(
            r"~", required_name=False, also_simple=False, with_preparation=False
        )

        self.comment_inline_pattern = re.compile(r"--(.*)$", re.MULTILINE)
        self.comment_block_pattern = re.compile(r"\[-\s*(.*?)\s*-\]", re.DOTALL)
        # Inside a note the comments are removed before anything else is read,
        # the one that starts first winning: "[- a -- b -]" is one comment.
        self.comment_any_pattern = re.compile(r"--[^\n]*|\[-[\s\S]*?-]")
        # The white space after the marker stays on its line: a greedy "\s*"
        # swallows the line break of a bare ">" and eats the next line too.
        self.note_pattern = re.compile(r"^>[ \t]*(.*)$", re.MULTILINE)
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

        # Find notes. A note is one paragraph: the spec joins consecutive
        # ">" lines into one, dropping the markers, so formatting can run
        # from one line into the next ("*very" then "> important*").
        note_groups: list[list] = []
        for match in self.note_pattern.finditer(text):
            gap = text[note_groups[-1][1] : match.start()] if note_groups else ""
            if note_groups and "\n" in gap and not gap.strip():
                group = note_groups[-1]
                group[1] = match.end()
                group[2].append(match.group(1).strip())
                group[3].append(match.group(0))
            else:
                note_groups.append(
                    [
                        match.start(),
                        match.end(),
                        [match.group(1).strip()],
                        [match.group(0)],
                    ]
                )
        for start, end, lines, raw_lines in note_groups:
            # A comment inside a note goes like anywhere else: the grammar
            # finds comments first, whichever starts leftmost, and the note
            # keeps the white space around the hole they leave.
            text_lines = self.comment_any_pattern.sub(
                "", " ".join(line for line in lines if line)
            )
            note = Note(text=text_lines.strip())
            all_matches.append((start, end, note, "\n".join(raw_lines)))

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
