# Cooklang spec conformance

Tracking document for how closely `pycooklang` matches the maintained
Cooklang specification, and what is left to do.

## What we measure against

The spec lives in [cooklang/spec](https://github.com/cooklang/spec):

| File | Use |
| --- | --- |
| `README.md` | the prose spec, same text as <https://cooklang.org/docs/spec/> |
| `EBNF.md` | the formal grammar; authoritative for parsing questions |
| `conventions.md` | shopping lists, pantry, scaling, canonical metadata |
| `tests/canonical.yaml` | the official conformance suite (version 10, 99 tests) |

A test passes when the steps and metadata we produce match the expected
steps and metadata. Notes are not compared yet (they live in their own list
in the canonical format, see gap 4).

## Current state

Measured with `tests/canonical.yaml` version 10 on branch
`fix/multilingual-parsing`:

```
pycooklang 2.2.1 (main)              42 / 99
fix/multilingual-parsing             50 / 99     no regressions
```

Fixed on that branch: `testQuantityAsText`,
`testIngredientExplicitUnitsWithSpaces`, `testEquipmentQuantityOneWord`,
`testEquipmentQuantityMultipleWords` (quantities and units inside the braces),
`testInvalidMultiWordIngredient` and `testInvalidMultiWordCookware` (a name may
not start with white space), `testSingleWordCookwareWithPunctuation` and
`testSingleWordIngredientWithPunctuation` (braced names take punctuation) and
`testMetadataMultiwordKeyWithSpaces` (a key may have white space before the
colon, and a front matter that is not a mapping no longer crashes).

A cookware amount is now rendered in markdown too: `#ramekins{4-6}` gives
`*4-6 ramekins*`. HTML and LaTeX printed it already, and `conventions.md` says
such a range is "only displayed and added up", so dropping it in the main
output format was wrong.

To re-run, fetch the suite and compare against it:

```sh
curl -sO https://raw.githubusercontent.com/cooklang/spec/main/tests/canonical.yaml
```

```python
import yaml
from pycooklang.parser import CooklangParser

def actual(text):
    """Our steps in the canonical shape: lists of typed items."""
    steps = []
    for step in CooklangParser().parse(text).steps:
        items = []
        for token in step.tokens:
            kind = type(token).__name__
            if kind == "TextToken":
                items.append({"type": "text", "value": token.text})
            elif kind == "IngredientToken":
                i = token.ingredient
                items.append({"type": "ingredient", "name": i.name,
                              "quantity": i.quantity, "units": i.unit})
            elif kind == "CookwareToken":
                c = token.cookware
                items.append({"type": "cookware", "name": c.name,
                              "quantity": c.quantity})
            elif kind == "TimerToken":
                t = token.timer
                items.append({"type": "timer", "name": t.name,
                              "quantity": t.duration, "units": t.unit})
        if items:
            steps.append(items)
    return steps

for name, test in yaml.safe_load(open("canonical.yaml"))["tests"].items():
    if actual(test["source"]) != test["result"]["steps"]:
        print("FAIL", name)
```

## Remaining 49 failures, grouped by the PR that would fix them

### 1. Quantity model: defaults, fractions, ranges

The canonical format is typed, ours is `int | float | str | None`.

- **No amount means `quantity: "some"`** for ingredients:
  `testIngredientNoUnits`, `testIngredientNoUnitsNotOnlyString`,
  `testIngredientWithoutStopper`, `testIngredientMultipleWordsWithLeadingNumber`,
  `testMultiWordIngredientNoAmount`, `testMutipleIngredientsWithoutStopper`,
  `testOptionalSingleWordIngredient`, `testOptionalMarkerOnlyOnce`,
  `testQuestionMarkAfterIngredient`, `testSingleWordIngredientWithPunctuation`,
  `testSingleWordIngredientWithUnicodePunctuation`,
  `testIngredientWithUnicodeWhitespace`
- **No amount means `quantity: 1`** for cookware: `testEquipmentOneWord`,
  `testEquipmentMultipleWords`, `testOptionalCookware`,
  `testSingleWordCookwareWithPunctuation`,
  `testSingleWordCookwareWithUnicodePunctuation`,
  `testCookwareWithUnicodeWhitespace`, plus `testEquipmentMultipleWordsWithSpaces`
  and `testEquipmentMultipleWordsWithLeadingNumber`, where `#pan{ }` currently
  yields the quantity `" "` (the spec notes say braces holding only white space
  hold no amount)
- **`quantity`/`units`/`name` keys are always present** (`units: ""`,
  `name: ""` for an unnamed timer): `testMultiWordIngredient`,
  `testIngredientImplicitUnits`, `testQuantityDigitalString`,
  `testRangeLikeTextStaysText`, `testRangeThreeNumbersIsText`,
  `testRangeOpenEndedIsText`, `testIngredientWithEmoji`, `testTimerInteger`,
  `testTimerDecimal`, `testTimerFractional`, `testTimerRange`
- **Fractions are numbers**: `{1/2}` is `0.5`, `{1 1/2}` is `1.5`
  (`testFractions`, `testFractionsWithSpaces`, `testIngredientRangeFraction`)
- **Ranges are a start and an end**: `{2-3}` is `{start: 2, end: 3}`, so a
  range can be scaled and converted (`testIngredientRange`,
  `testIngredientRangeEnDash`, `testIngredientRangeDecimal`,
  `testIngredientRangeFraction`, `testIngredientRangeMixedNumber`,
  `testIngredientRangeWithSpaces`, `testTimerRange`)
- **The `=` fixed marker** would need to survive as a flag so a locked quantity
  does not scale; today it is stripped when the amount is normalised

This is the PR that makes amounts multipliable, and it is where a locale or
`decimal_separator` setting belongs: the same setting should be used to parse
`{1,5%l}` and to render `1.5` back as `1,5`. The grammar itself reads `1,5` and
`½` as text (see `testQuantityDigitalString` for how text quantities look), so
reading them as numbers has to be opt-in.

### 2. Notes are not steps

A line holding only a comment is a blank line for the spec, and a note belongs
in a separate `notes` list, each note a list of text runs that carry `strong`,
`emphasis` and `link` where they apply. We keep a note as a step holding a note
token, so the runs never appear in the tree. The canonical tests cannot see
that difference — they compare `steps` alone — but the shape is ours, not the
spec's.

A note paragraph itself is now read the way the spec describes: consecutive
`>` lines are one note, the markers dropped and the lines joined, so
`testNoteMultipleLines`, `testNoteFormatting` and `testNoteFormattingAcrossLines`
pass, and a comment inside a note is removed like anywhere else
(`testNoteCommentInsideFormatting`, which expects the text `"Use  herbs"`).
Before that, the two lines left a stray newline in the step and put two
blockquotes on the page. The serving is unchanged: a note is still a step here.

Separate from that, and fixed: a comment used to be *rendered*. The spec says
"The comments are removed, and the rest is parsed after that", and the
canonical format has no comment item at all — a comment is simply gone from
the step. Our token printed itself as `*(text)*` in markdown,
`<em>(text)</em>` in HTML and `\textit{text}` in LaTeX, so an author note
(and any markup the comment swallowed, such as `#small cutter{}`) reached the
page. Both kinds are now invisible in every format, and the two that keep
source text a page never shows use a real comment there: `<!-- text -->` in
markdown and HTML, `% text` in LaTeX.

### 3. Line breaks

A soft line break inside a paragraph reads as a space, we keep the newline
(`testMetadataBreak`, `testCommentsAfterIngredients`, expected text
`"  and some text"`). Unicode white space already works: the
`…WithUnicodeWhitespace` tests fail only on the quantity default of gap 1.

### 4. Grammar details

- **A timer needs no braces**: `~rest` is a timer named `rest`
  (`testSingleWordTimer`, `testSingleWordTimerWithPunctuation`,
  `testSingleWordTimerWithUnicodePunctuation`, `testInvalidMultiWordTimer`);
  our timer pattern requires `{}` (`also_simple=False`)
- **`@` followed by white space is plain text**: `Message @ example{}`
  (`testInvalidMultiWordIngredient`, `testInvalidMultiWordCookware`,
  `testMultiWordIngredientNoAmount`); our name pattern allows a leading space
  because `\s` is in its first character position
- **A word ends at punctuation** (`word = { character - white space -
  punctuation character }-`): the braced form is fixed, but the unbraced form is
  still `\w+`, so it stops at more characters than the grammar does
  (`@tomate+basilic` gives `tomate`). `\w` cannot express "not punctuation";
  that needs the `regex` module or a class generated from `unicodedata`
- **Emoji and other symbols may be a name**: a *braced* name takes them now
  (`@🧂{1}`), but unbraced `@🧂` gives nothing, for the reason above
  (`testIngredientWithEmoji`)
- **Escapes** (`name start = escape | …`): `\@salt` is text and `@sea salt\{x{}`
  is the ingredient `sea salt{x`. Not implemented at all — no canonical test
  covers it yet, so this is the one gap found in `EBNF.md` without a failing test
- **A preparation belongs to an ingredient only**: `EBNF.md` carries the
  `preparation` rule on `one word ingredient` and `multiword ingredient`, and
  on no other component. After `#name{}` or `~name{}` a `(...)` is therefore
  plain step text and stays in the step, as written. cooklang-rs reads it as a
  note on any component instead — its grammar is `component = c_kind modifiers?
  c_body note?` and its `Cookware` and `Timer` models both carry `note` — so
  `#round cutter{}(1-1.5cm diameter)` is a cookware note there. No canonical
  test covers it. Fixed here: the parentheses used to be matched by the shared
  pattern and dropped, because only `Ingredient` has a field to keep them.

### 5. Metadata

Fixed here: white space before the colon is accepted
(`cooking time    :30 mins` is the key `cooking time`) and a front matter that
is not a mapping yields empty metadata instead of raising `AttributeError`.
The lenient fallback only runs when YAML itself does not produce a mapping, so
ordinary front matter with lists and nesting is still read by PyYAML.

## Language

`conventions.md` lists `locale` as canonical metadata ("used for
spelling/grammar during edits, and for pluralisation of amounts"). One setting
covers both halves of that, because they are the same fact:

```python
CooklangParser(settings=RecipeSettings(language="de"))
# headings: Zutaten / Geräte / Zubereitung, marker "(optional)", title "Rezept"
# numbers:  1,5 in, 1,5 out (decimal separator ",")
```

Only the labels the library adds are translated. Ingredient names, section
titles and units are the writer's words and never touched. The default is
English with the "." the grammar calls a number, so a caller that asks for no
language gets exactly the canonical reading.

Deliberate: the `locale:` key in a recipe's front matter is *not* applied
automatically. The language a page is rendered in is the reader's choice, not
the author's.

## Good news

Nothing above is a regression from the branch that added this file: the tests
it fixed are listed under "Current state", and the conformance number went
from 42 to 50, never down.
