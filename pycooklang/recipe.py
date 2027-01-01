"""A whole recipe and its renderers."""

from dataclasses import dataclass, field
from pathlib import Path

from pycooklang.models import Cookware, Ingredient, Section, Timer
from pycooklang.settings import RecipeSettings
from pycooklang.tokens import Step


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
