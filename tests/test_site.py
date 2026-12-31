"""Tests of the reader and of the renderer: `python3 -m unittest`."""
import unittest

from sitegen.formula import formula
from sitegen.lean import parse
from sitegen.text import Renderer, title, without_credits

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
        self.assertEqual(without_credits("**A.** Text. For a scheme [Stacks, Tag 01XZ] applies.",
                                         lambda tag, part: f"[Lemma 1.2.3](/a/#{tag})"),
                         "**A.** Text. For a scheme [Lemma 1.2.3](/a/#01XZ) applies.")

    def test_labels(self):
        self.check("**Lemma 7.2** (`lem:mates`). Text (Setup 7.1, `setup:mates`).",
                   "**Lemma 7.2**. Text (Setup 7.1).")

    def test_title(self):
        self.assertEqual(title("Stacks 01XZ: a title", "A/B"), "A title")
        self.assertEqual(title("", "A/FooBar"), "Foo bar")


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

    def test_markup_is_escaped(self):
        self.assertNotIn("<script", self.r.render("<script>alert(1)</script> `<script>`"))

    def test_diagram(self):
        out = self.r.render("\\begin{displaymath}\\begin{tikzcd} A \\arrow[r, \"f\"] & B \\end{tikzcd}\\end{displaymath}")
        self.assertIn(">f</span>", out)
        self.assertEqual(out.count("marker-end"), 1)


if __name__ == "__main__":
    unittest.main()
