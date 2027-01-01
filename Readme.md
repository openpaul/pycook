# PyCook

This package is a cooklang parser.

I mostly develop this to be able to handle cooklang files for my cookbook.

It aims to be feature complete and compatible with the specs listed here:

[https://cooklang.org/docs/spec/](https://cooklang.org/docs/spec/)

[`docs/spec-conformance.md`](docs/spec-conformance.md) tracks how far along it
is, measured against the canonical test suite of
[cooklang/spec](https://github.com/cooklang/spec), and lists what is left.

It should not be very opinionated, for example it does not enforce special
units. You can use SI units or any other unit you want.

You may use this as you please under the LICENSE given.

## Usage

```sh
pip install git+https://github.com/openpaul/pycook
```

The core class is called `Recipe`.

### Read from file

```python
from pycooklang import read_cook

recipe = read_cook("recipe.cook")
print(recipe.title)
```

### Parse from string

```python
from pycooklang import CooklangParser

parser = CooklangParser()
recipe = parser.parse("Boil @water{1%L} in a #pot{} for ~{10%min}.")

recipe.ingredients  # [Ingredient(name='water', quantity=1, unit='L', ...)]
recipe.cookware     # [Cookware(name='pot', quantity=None, optional=False)]
recipe.timers       # [Timer(name=None, duration=10, unit='min', ...)]
len(recipe)         # 1, the number of steps
```

Each step keeps both the source it came from and the pieces it was made of:
`step.text`, `step.tokens` (text, ingredient, cookware, timer, comment and
note tokens with their positions) and `step.ingredients`, `step.cookware`,
`step.timers`, `step.comments`.

### Render

```python
recipe.to_markdown()
recipe.to_html()
recipe.to_latex()
recipe.to_text()
```

Comments never reach the output, exactly as the spec says: a `--` or
`[- ... -]` note stays in the markdown and LaTeX source in a form the page
does not show, and is dropped from plain text. It is still available as data
in `step.comments`.

### Language

`RecipeSettings` decides which words a renderer emits and which decimal
separator a number is written with. German, French, Spanish and Italian are
built in; an unknown language keeps the English words and the `.` the grammar
writes.

```python
from pycooklang import CooklangParser, RecipeSettings

parser = CooklangParser(settings=RecipeSettings(language="de"))
recipe = parser.parse("Add @flour{1,5%kg}.")

recipe.ingredients[0].quantity  # 1.5
recipe.to_markdown()            # "## Zutaten", "## Geräte", "## Zubereitung"
```

Without that setting the grammar wins and `{1,5%kg}` stays the text `1,5`,
because the spec reads a quantity that is not a plain number as text. The
separator is not a second switch: it follows the language, so `1.5` is
written back as `1,5` in German and `1.5` in English.

For a whole cookbook, `latex_document` turns a folder of `.cook` files into
one document, and the language travels along:

```python
from pathlib import Path

from pycooklang import latex_document

tex = latex_document(Path("recipes"), title="My cookbook", language="de")
```

## Issues

If you figured out how to use this, feel free to open an issue and I'll take a
look at it.
