"""Tests of the reader and of the renderer: `python3 -m unittest`."""
import unittest

from sitegen.formula import formula
from sitegen.lean import parse
from sitegen.text import Renderer, key, opening, statement, title, typeset, without_credits
from sitegen.typed import tikzcd

SOURCE = '''module

public import A.B

/-!
# A title

A summary.

## References
-/

@[expose] public section

namespace DCAG.Foo

/-- **Lemma 1.2** (`lem:bar`). A statement. -/
@[paper GL26 "lem:bar"]
theorem bar : True := trivial

/-- Hidden. -/
private lemma hidden : True := trivial

@[simp] lemma baz : True := trivial

noncomputable def
    qux : Nat := 0

/- theorem commented : True -/
end DCAG.Foo
'''


class Reader(unittest.TestCase):
    def test_file(self):
        f = parse("A/C", SOURCE)
        self.assertEqual((f.title, f.summary, f.imports), ("A title", "A summary.", ["A.B"]))
        self.assertEqual([d.name for d in f.decls], ["DCAG.Foo.bar", "DCAG.Foo.baz", "DCAG.Foo.qux"])
        bar = f.decls[0]
        self.assertTrue(bar.main)
        self.assertEqual((bar.line, bar.papers[0].key, bar.papers[0].label), (19, "GL26", "lem:bar"))


class Credits(unittest.TestCase):
    def check(self, before, after):
        self.assertEqual(without_credits(before), after)

    def test_citations(self):
        self.check("**[Stacks, Tag 01XZ].** A module is coherent.", "A module is coherent.")
        self.check("`f` is flat (Stacks 01XZ).", "`f` is flat.")
        self.check("No declaration here carries a `stacks` tag.\n\nText.", "Text.")

    def test_code_is_kept(self):
        self.check("Let `g : S' ⟶ S` be flat ([Stacks, Tag 01XZ]).", "Let `g : S' ⟶ S` be flat.")

    def test_own_result(self):
        def result(tag, part):
            return {"01XZ": f"[Lemma 1.2.3](/a/#{part})", "01XY": "the flatness of `f`"}.get(tag)
        for before, after in {
                "By [Stacks, Tag 01XZ] (2), it is flat.": "By [Lemma 1.2.3](/a/#2), it is flat.",
                "The Tag 01XY applies.": "The flatness of `f` applies.",
                "Text. Stacks 01XY applies.": "Text. The flatness of `f` applies.",
                "See Stacks 01XZ and 01XY.": "See [Lemma 1.2.3](/a/#) and the flatness of `f`."}.items():
            self.assertEqual(without_credits(before, result), after)

    def test_no_result(self):
        lost = []
        self.assertEqual(without_credits("It is flat by Stacks 00AA. Stacks 00AB applies. Good.", lost=lost.append),
                         "It is flat. Good.")
        self.assertEqual(lost, ["00AB"])

    def test_labels(self):
        self.check("**Lemma 7.2** (`lem:mates`). Text (Setup 7.1, `setup:mates`).",
                   "**Lemma 7.2**. Text (Setup 7.1).")

    def test_title(self):
        self.assertEqual(title("Stacks 01XZ: a title", "A/B"), "A title")
        self.assertEqual(title("", "A/FooBar"), "Foo bar")


class PlainEnglish(unittest.TestCase):
    def test_the_symbols_of_a_note(self):
        self.assertEqual(typeset("(fm) for any morphisms f_i and any K"), "(fm) for any morphisms $f_{i}$ and any $K$")
        self.assertEqual(typeset("(Li^*A)"), "($Li^{*}A$)")

    def test_lean_is_left_out(self):
        said, unclear = statement("Let `f` be flat. Then `f` is open. This is `Foo.bar_baz` in Mathlib.")
        self.assertEqual((said, unclear), ("Let `f` be flat. Then `f` is open.", []))

    def test_unclear(self):
        sentence = "If `Foo.bar f` holds, see [A](/a/), then `f` is open."
        self.assertEqual(statement("Let `f` be flat. " + sentence), ("Let `f` be flat.", [sentence]))
        table = {key(sentence): "If `f` is good, see [#1], then `f` is open."}
        self.assertEqual(statement(sentence, table), ("If `f` is good, see [A](/a/), then `f` is open.", []))
        self.assertEqual(key(sentence), key(sentence.replace("/a/", "/b/")))

    def test_title(self):
        self.assertEqual(title("Flatness, at any universes", "A/B"), "Flatness")
        self.assertEqual(title("About `Foo.bar_baz`", "A/FlatCover/Basic"), "Flat cover")

    def test_opening(self):
        self.assertEqual(opening("Let `X. A` be $a. B$. Then it holds."), "Let `X. A` be $a. B$.")

    def test_typed_diagram(self):
        self.assertEqual(tikzcd("X' --g--> X\n|f        |\nv         v\nY' -----> Y"),
                         '\\begin{tikzcd}X\' \\arrow[r, "{g}"] \\arrow[d, "{f}"] & X \\arrow[d] \\\\ '
                         "Y' \\arrow[r] & Y\\end{tikzcd}")
        self.assertIsNone(tikzcd("a b\nc d"))


class Formulas(unittest.TestCase):
    def test_mathematics(self):
        self.assertEqual(formula("Rf_*(𝒪_X) ≅ E"), r"Rf_{*}(\mathcal{O}_{X})\cong E")
        self.assertEqual(formula("Hʲ(K) ⊗[R] M"), r"H^{j}(K)\otimes _{R}M")

    def test_code(self):
        for code in ("fun x ↦ x", "IsFinite f", "U.ι", "f : M →ₗ N", "Type u", "a^^b", "{x"):
            self.assertIsNone(formula(code), code)


class Rendering(unittest.TestCase):
    def setUp(self):
        self.r = Renderer(lambda k: "/b/" if k == "GL26" else None, lambda c: "/n/" if c == "name" else None,
                          {("GL26", "lem:a"): ("Lemma", "1.2")})

    def test_markdown(self):
        self.assertEqual(self.r.render("**A** `name` $x<y$ [GL26, §2]"),
                         '<p><b>A</b> <a href="/n/"><code>name</code></a> <span class="m">x&lt;y</span> '
                         '[<a href="/b/">GL26</a>, §2]</p>')
        self.assertIn("<ul><li>one two</li>", self.r.render("* one\n  two\n* three"))

    def test_tex(self):
        self.assertEqual(self.r.render(r"By \Cref{lem:a}, \emph{good}.", tex=True, key="GL26"),
                         "<p>By Lemma 1.2, <em>good</em>.</p>")

    def test_citation_of_a_manuscript(self):
        r = Renderer(lambda key: f"/b/{key}/", lambda code: None, {}, cited={("GL26", "Doe:2001"): "Doe01"})
        self.assertEqual(r.render(r"By \cite[Lemma 1]{Doe:2001}, $a = b$ (\textrm{see}).", tex=True, key="GL26").split(",")[0],
                         '<p>By [<a href="/b/Doe01/">Doe01</a>')
        self.assertIn(r"\text{[Doe01, Lemma 1]}", r.render(r"$a \text{ by } \cite[Lemma 1]{Doe:2001}$", tex=True, key="GL26"))

    def test_composition(self):
        self.assertEqual(formula("f ≫ g ≫ h = k"), formula("h ∘ g ∘ f = k"))
        self.assertEqual(formula("R(f ≫ g)_*"), formula("R(g ∘ f)_*"))
        self.assertIn(r"\gg", formula("n ≫ 0"))

    def test_markup_is_escaped(self):
        self.assertNotIn("<script", self.r.render("<script>alert(1)</script> `<script>`"))

    def test_diagram(self):
        out = self.r.render("\\begin{displaymath}\\begin{tikzcd} A \\arrow[r, \"f\"] & B \\end{tikzcd}\\end{displaymath}")
        self.assertIn(">f</span>", out)
        self.assertEqual(out.count("marker-end"), 1)


if __name__ == "__main__":
    unittest.main()
