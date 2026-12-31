"""Turns mathematics typed in Unicode, such as `Rf_*(𝒪_X) ≅ E`, into TeX."""
import re
import unicodedata

_WORDS = set("""Spec Proj Hom Ext Tor Tot QCoh Coh Mod Perf Ab Sh Pic Gal Aut End Isom Sym Div Supp supp Ass Ann Frac Gr gr
    dim depth rank rk ker coker im id pr codim deg lim colim holim hocolim cone Cone char max min sup inf det tr length pd
    RHom RHom LHom PSh Cl Br Quot Hilb Gal Fitt Sch Set Grp Ring Bl Reg Sing Sm trdeg ht Rad rad Nil Tors Cov Diff Der
    Rlim Llim qc coh perf GL SL PGL fm FM sSet Vect Alg et fppf Zar id cosk sk const pt Kos Cech diag ord div mod and or for in
    if with all some of on is the to""".split())
_PLAIN = set("and or for in if with all some of on is the to mod".split())
_SYMBOLS = {
    "⟶": r"\to ", "→": r"\to ", "⥤": r"\to ", "←": r"\leftarrow ", "⟵": r"\leftarrow ", "↪": r"\hookrightarrow ",
    "↠": r"\twoheadrightarrow ", "⇉": r"\rightrightarrows ", "⟹": r"\implies ", "⇒": r"\Rightarrow ", "⇔": r"\iff ",
    "↔": r"\leftrightarrow ", "⟺": r"\iff ", "↦": r"\mapsto ", "⊣": r"\dashv ", "≅": r"\cong ", "≃": r"\simeq ", "≈": r"\approx ",
    "≤": r"\le ", "≥": r"\ge ", "≠": r"\ne ", "∈": r"\in ", "∉": r"\notin ", "∋": r"\ni ", "⊆": r"\subseteq ", "⊇": r"\supseteq ",
    "⊂": r"\subset ", "⊃": r"\supset ", "⊊": r"\subsetneq ", "∩": r"\cap ", "∪": r"\cup ", "⊓": r"\sqcap ", "⊔": r"\sqcup ",
    "×": r"\times ", "⊗": r"\otimes ", "⊕": r"\oplus ", "⊞": r"\boxplus ", "⊠": r"\boxtimes ", "∘": r"\circ ", "•": r"\cdot ",
    "·": r"\cdot ", "⋅": r"\cdot ", "∧": r"\wedge ", "∨": r"\vee ", "¬": r"\neg ", "∀": r"\forall ", "∃": r"\exists ",
    "∅": r"\varnothing ", "∞": r"\infty ", "∂": r"\partial ", "∣": r"\mid ", "∤": r"\nmid ", "∖": r"\setminus ", "⧸": "/", "…": r"\dots ",
    "⋯": r"\cdots ", "≫": r"\mathbin{\gg}", "⋙": r"\mathbin{\ggg}", "♯": r"\sharp ", "♭": r"\flat ", "⋀": r"\bigwedge ", "⋁": r"\bigvee ", "⨁": r"\bigoplus ", "⨂": r"\bigotimes ", "∑": r"\sum ", "∏": r"\prod ",
    "∐": r"\coprod ", "⨿": r"\amalg ", "⋃": r"\bigcup ", "⋂": r"\bigcap ", "⨆": r"\bigsqcup ", "√": r"\surd ", "⊥": r"\bot ",
    "⊤": r"\top ", "≪": r"\ll ", "≡": r"\equiv ", "∼": r"\sim ", "~": r"\sim ", "⟨": r"\langle ", "⟩": r"\rangle ", "⟦": "[", "⟧": "]",
    "‖": r"\| ", "—": None, "–": "-", "−": "-", "⊢": None, "⤳": r"\rightsquigarrow ", "⇀": r"\rightharpoonup ", "ᘁ": r"^\vee ",
    "≔": None, "%": r"\%", "&": None, "#": r"\#", "ℓ": r"\ell ", "∗": "*", "⋆": r"\star ", "□": r"\square ", "⇑": None, "↑": None, "ı": None}
_BLACKBOARD = {"ℕ": "N", "ℤ": "Z", "ℚ": "Q", "ℝ": "R", "ℂ": "C", "ℙ": "P", "ℍ": "H", "𝔸": "A", "𝔽": "F", "𝔾": "G", "𝕜": "k", "𝟙": "1"}
_GREEK = dict(zip("αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩ", """alpha beta gamma delta varepsilon zeta eta theta iota kappa lambda mu
    nu xi pi rho sigma tau upsilon varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega""".split()))
_GREEK |= {"ϕ": "phi", "ϖ": "varpi", "ϵ": "epsilon", "ϑ": "vartheta", "ς": "varsigma"}
_TOKEN = re.compile(r"\s+|[A-Za-z]+|\d+|.", re.S)


_ACCENTS = {"\u0304": "bar", "\u0305": "bar", "\u0303": "tilde", "\u0302": "hat", "\u0307": "dot", "\u20d7": "vec"}


class _Code(Exception):
    """The text is not a formula."""


def _script(c):
    """`("^", "2")` for a superscript two, `("_", "i")` for a subscript i."""
    if len(c) != 1:
        return None
    kind, _, value = unicodedata.decomposition(c).partition(" ")
    if kind not in ("<super>", "<sub>") or " " in value:
        return None
    return "^" if kind == "<super>" else "_", chr(int(value, 16)).replace("−", "-")


def _letter(c):
    """A letter of a mathematical alphabet."""
    name = unicodedata.name(c, "")
    m = re.fullmatch(r"(?:MATHEMATICAL )?(BOLD |)(SCRIPT|FRAKTUR|BLACK-LETTER|DOUBLE-STRUCK|BOLD) (CAPITAL|SMALL) (\w)", name)
    if not m:
        return None
    letter = m[4] if m[3] == "CAPITAL" else m[4].lower()
    font = {"SCRIPT": "mathcal" if m[3] == "CAPITAL" else "mathscr", "DOUBLE-STRUCK": "mathbb", "BOLD": "mathbf"}.get(m[2], "mathfrak")
    return rf"\{font}{{{letter}}}" if font != "mathscr" else None


class _Reader:
    def __init__(self, text):
        self.tokens = _TOKEN.findall(text)
        self.i = 0

    def peek(self, k=0):
        return self.tokens[self.i + k] if self.i + k < len(self.tokens) else ""

    def word(self, w, script):
        if len(w) == 1:
            return w
        if script:
            return rf"\mathrm{{{w}}}"
        if w in _PLAIN:
            return rf"\text{{ {w} }}"
        if w in _WORDS:
            return rf"\operatorname{{{w}}}"
        if len(w) == 2 and w[0] in "RLQ":           # a derived functor, the localization functor
            return w[0] + w[1]
        if w[0] in "RL" and w[1:] in _WORDS:
            return rf"{w[0]}\operatorname{{{w[1:]}}}"
        raise _Code

    def group(self):
        """The argument of a `^` or `_`."""
        t = self.peek()
        if t == "{":
            self.i += 1
            return self.formula(script=True, end="}")
        if t == "(":
            self.i += 1
            return "(" + self.formula(script=True, end=")") + ")"
        self.i += 1
        if t in "*!+×" and t:
            return {"*": "*", "×": r"\times"}.get(t, t)
        if t == "-" and self.peek().isdigit():
            self.i += 1
            return "-" + self.tokens[self.i - 1]
        if not t or t.isspace() or t in ")]},;:=[":
            raise _Code
        return self.atom(t, True)

    def atom(self, t, script):
        if t.isascii():
            if t.isalpha():
                return self.word(t, script)
            if t.isdigit() or t in "()[]+-=/<>,;.!|*'":
                return t
            if t == ":":
                return ":" if script else r"\colon "
            raise _Code
        if t == "•" and script:
            return r"\bullet "
        if t in _SYMBOLS:
            if _SYMBOLS[t] is None:
                raise _Code
            return _SYMBOLS[t]
        if t in _GREEK:
            return "\\" + _GREEK[t] + " "
        if t in _BLACKBOARD:
            return rf"\mathbb{{{_BLACKBOARD[t]}}}" if t not in "𝟙𝕜" else {"𝟙": r"\mathbf{1}", "𝕜": r"\Bbbk "}[t]
        found = _letter(t)
        if not found:
            raise _Code
        return found

    def formula(self, script=False, end=""):
        out, used = [], set()               # the scripts that the last symbol carries
        operand = False                     # whether that symbol is an object, not an operation

        def attach(sign, value):
            if sign in used or not out and not script or sign == "^" and "'" in used and out[-1] != "'":
                raise _Code
            used.add(sign)
            out.append(f"{sign}{{{value}}}")
        while self.i < len(self.tokens):
            t = self.peek()
            self.i += 1
            if t == end:
                return "".join(out)
            if t.isspace():
                after = self.peek()
                # Lean's application `f x` keeps its space.
                if operand and (after[:1].isalpha() or after[:1].isdigit() or after in tuple("([{")):
                    out.append(r"\ ")
                continue
            if t in "^_":
                attach(t, self.group())
                continue
            if t == "ᵁ":                        # Lean's `f ⁻¹ᵁ U`
                continue
            if t in _ACCENTS:
                if not out or used:
                    raise _Code
                out[-1] = rf"\{_ACCENTS[t]}{{{out[-1]}}}"
                continue
            if t in "+*" and out and out[-1] == r"\to " or t in "→" and _script(self.peek()):
                raise _Code                     # Lean's `→+`, `→ₗ`
            if t in "ℰℋ𝓔𝓗𝒽" and self.peek() in ("om", "xt", "om'"):
                self.i += 1
                out.append(rf"\mathcal{{{'H' if t in 'ℋ𝓗' else 'E' if self.tokens[self.i - 1] == 'xt' else 'H'}}}"
                           rf"\mathit{{{self.tokens[self.i - 1]}}}")
                used, operand = set(), True
                continue
            s = _script(t)
            if s:
                value = s[1]
                while (n := _script(self.peek())) and n[0] == s[0]:
                    value += n[1]
                    self.i += 1
                attach(s[0], value)
                continue
            if t == "'":
                if "^" in used:
                    raise _Code
                out.append("'")
                used.add("'")
                continue
            operand = t[0].isalpha() or t[0].isdigit() or t in ")]}{"
            if t in _WORDS and len(t) > 1:      # an operator sets its own space
                operand = False
            if t == "{":
                out.append(r"\{" + self.formula(script, "}") + r"\}")
            elif t in "×⊗" and self.peek() == "[":        # Lean's `A ⊗[R] B`
                self.i += 1
                out.append(_SYMBOLS[t] + "_{" + self.formula(True, "]") + "}")
                used, operand = {"_"}, False
                continue
            elif t == "|" and self.tokens[self.i - 2:self.i - 1] == [" "] and self.peek() == " ":
                out.append(r"\mid ")
            else:
                out.append(self.atom(t, script))
            used = set()
        if end:
            raise _Code
        return "".join(out)


def formula(code):
    """The TeX of `code`, or `None` if it is Lean code rather than a formula."""
    if re.search(r":=|@|\w\.\w|\.\{|[<{]\||\|_\w+\.|\$|\\|\"|`|::|\b(?:fun|by|Type|Prop|Sort)\b|\(\w+ :|\{\w+ :", code):
        return None
    if re.fullmatch(r"[A-Z]?[a-z]{2,}", code):
        return None
    if sum(code.count(c) for c in "([{") != sum(code.count(c) for c in ")]}"):
        return None
    try:
        return re.sub(r"\s+", " ", _Reader(unicodedata.normalize("NFC", code)).formula()).strip() or None
    except _Code:
        return None
