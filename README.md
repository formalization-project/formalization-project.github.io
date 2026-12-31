# The site of the Formalization Project

<https://formalization-project.github.io> shows the public declarations of
[`lankp/Formalization-Project`](https://github.com/lankp/Formalization-Project), ordered as its `library/`.
Every hour a workflow compares the library's `main` with `SOURCE`, the published commit, and rebuilds the site
when they differ.  The text is the library's, put in plain English: a mistake in a statement is corrected in the library.

| File | Content |
|---|---|
| `sections.toml` | the chapters and their sections; the one file to edit when the library is reorganized |
| `results.tsv` | what stands for a cited result that no declaration of the library is tagged with |
| `sentences.tsv` | plain mathematics for the sentences of the library that name Lean code |
| `proofs/` | proofs of the results that no manuscript prints, by part and chapter |
| `build.py` | builds the site |
| `check.py` | checks links, that no file or declaration is missing, and that the results are in plain English |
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
- Each main result has a page of its own: the statement, the link to its Lean source and its proof.  The proof is that of
  the manuscript the result comes from, else the one in `proofs/`, written from the proof in Lean.  Without either, the
  page has no heading "Proof".
- An entry of `proofs/` begins with the Lean name and the key of the statement.  `[[name]]` cites a numbered result,
  `[[words|name]]` any other declaration.  A proof lapses when the statement in Lean changes; the workflow then lists it.
- Mathematics that a description writes in Unicode is typeset, and a diagram typed with letters is drawn.
- The site reads like a printed text.  Sentences on the Lean form or the proof in Lean are left out.  A sentence of the
  statement that names Lean code is replaced by its row in `sentences.tsv`; without one it is left out, and the page says
  that this part is only in the Lean source.  A row lapses when the library changes the sentence.
- For a main result whose description gives no statement, a row of `sentences.tsv` gives all of it.  It lapses when the
  description or the statement in Lean changes.
- The credit to the Stacks Project is on the page "Attribution".  In a description, a citation of it that only labels a
  statement is left out; one that a sentence needs is replaced by a link to the library's own result: the declaration
  tagged with it, else the one `results.tsv` names, there or in Mathlib, else the only one whose description opens with it.
  For a set-up, or a result that neither library states in full, `results.tsv` gives a description in words.
- A new citation with none of these is left out with the sentence that needs it.
- The workflow lists what was left out of the main results in the issue "Descriptions to settle", which it closes when all
  is settled: change the description in the library, or add a row to `results.tsv` or `sentences.tsv`.
