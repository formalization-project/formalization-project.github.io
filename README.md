# The site of the Formalization Project

<https://formalization-project.github.io> shows the public declarations of
[`lankp/Formalization-Project`](https://github.com/lankp/Formalization-Project), ordered as its `library/`.
Every hour a workflow compares the library's `main` with `SOURCE`, the published commit, and rebuilds the site
when they differ.  No text of the site is written here: a mistake in a statement is corrected in the library.

| File | Content |
|---|---|
| `sections.toml` | the chapters and their sections; the one file to edit when the library is reorganized |
| `build.py` | builds the site |
| `check.py` | checks links, and that no file or declaration of the library is missing |
| `sitegen/` | the reader of Lean files, the text renderer, the pages |
| `static/` | style, search, and [KaTeX](https://katex.org) (MIT licence) |
| `.github/workflows/site.yml` | builds, checks and publishes |

## Building

Python 3.11 or later suffices; neither Lean nor a build of the library is needed.

```bash
git clone --depth 1 https://github.com/lankp/Formalization-Project source
python3 build.py source _site
python3 check.py source _site
python3 -m http.server -d _site
```

`python3 -m unittest` runs the tests.

## What appears where

- A file belongs to the first section of `sections.toml` that matches its path, else its title.  A new file that
  matches none is listed under "Further results" of its chapter; `build.py` counts these.
- A chapter that `FORMALIZATION.md` lists and `sections.toml` does not is added at the end of its part.
- A section shows its tagged results in full and numbers them.  The numbers move with the library; the page of a
  file, with the Lean name as anchor, is the permanent address of a declaration.
- Mathematics that a description writes in Unicode is typeset; what `sitegen/formula.py` does not recognize stays code.
- Citations of the Stacks Project are left out of the descriptions; the credit is on the page "Attribution".  A sentence
  that needs the cited result names this site's own, or else "a known result".
