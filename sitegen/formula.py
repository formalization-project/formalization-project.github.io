"""Turns mathematics typed in Unicode, such as `Rf_*(𝒪_X) ≅ E`, into TeX."""
import re
import unicodedata

_WORDS = set("""Spec Proj Hom Ext Tor Tot QCoh Coh Mod Perf Ab Sh Pic Gal Aut End Isom Sym Div Supp supp Ass Ann Frac Gr gr
    dim depth rank rk ker coker im id pr codim deg lim colim holim hocolim cone Cone char max min sup inf det tr length pd
    RHom RHom LHom PSh Cl Br Quot Hilb Gal Fitt Sch Set Grp Ring Bl Reg Sing Sm trdeg ht Rad rad Nil Tors Cov Diff Der
    Rlim Llim qc coh perf GL SL PGL fm FM sSet Vect Alg et fppf Zar id cosk sk const pt Kos Cech diag ord div mod and or for in
    if with all some of on is the to
    Im Ker Coker Mor Fun Tr Qis Ac DQ WeakAss Loc Ind Pro Desc size reg gl closure height char Cat CRing Ch Jac Nat rad
    length Bound Arrows Sets Grpd isomorphism an range Hot Fib vol ev coev can res Res Cor Aff Alt sgn tors free""".split())
_PLAIN = set("isomorphism an and or for in if with all some of on is the to mod".split())
_SYMBOLS = {
    "⟶": r"\to ", "→": r"\to ", "⥤": r"\to ", "←": r"\leftarrow ", "⟵": r"\leftarrow ", "↪": r"\hookrightarrow ",
    "↠": r"\twoheadrightarrow ", "⇉": r"\rightrightarrows ", "⟹": r"\implies ", "⇒": r"\Rightarrow ", "⇔": r"\iff ",
    "↔": r"\leftrightarrow ", "⟺": r"\iff ", "↦": r"\mapsto ", "⊣": r"\dashv ", "≅": r"\cong ", "≃": r"\simeq ", "≈": r"\approx ",
    "≤": r"\le ", "≥": r"\ge ", "≠": r"\ne ", "∈": r"\in ", "∉": r"\notin ", "∋": r"\ni ", "⊆": r"\subseteq ", "⊇": r"\supseteq ",
    "⊂": r"\subset ", "⊃": r"\supset ", "⊊": r"\subsetneq ", "∩": r"\cap ", "∪": r"\cup ", "⊓": r"\sqcap ", "⊔": r"\sqcup ",
    "×": r"\times ", "⊗": r"\otimes ", "⊕": r"\oplus ", "⊞": r"\boxplus ", "⊠": r"\boxtimes ", "∘": r"\circ ", "•": r"\cdot ",
    "·": r"\cdot ", "⋅": r"\cdot ", "∧": r"\wedge ", "∨": r"\vee ", "¬": r"\neg ", "∀": r"\forall ", "∃": r"\exists ",
    "∅": r"\varnothing ", "∞": r"\infty ", "∂": r"\partial ", "∣": r"\mid ", "∤": r"\nmid ", "∖": r"\setminus ", "⧸": "/", "⁄": "/", "…": r"\dots ",
    "⋯": r"\cdots ", "≫": r"\mathbin{\gg}", "⋙": r"\mathbin{\ggg}", "♯": r"\sharp ", "♭": r"\flat ", "⋀": r"\bigwedge ", "⋁": r"\bigvee ", "⨁": r"\bigoplus ", "⨂": r"\bigotimes ", "∑": r"\sum ", "∏": r"\prod ",
    "∐": r"\coprod ", "⨿": r"\amalg ", "⋃": r"\bigcup ", "⋂": r"\bigcap ", "⨆": r"\bigsqcup ", "√": r"\surd ", "⊥": r"\bot ",
    "⊤": r"\top ", "≪": r"\ll ", "≡": r"\equiv ", "∼": r"\sim ", "~": r"\sim ", "⟨": r"\langle ", "⟩": r"\rangle ", "⟦": "[", "⟧": "]",
    "‖": r"\| ", "—": None, "–": "-", "−": "-", "⊢": None, "⤳": r"\rightsquigarrow ", "⇀": r"\rightharpoonup ", "ᘁ": r"^\vee ",
    "𝟭": r"\mathrm{id}", "⨯": r"\times ", "⋊": r"\rtimes ", "≌": r"\simeq ", "⨅": r"\bigwedge ", "◁": r"\lhd ", "▷": r"\rhd ",
    "≔": None, "%": r"\%", "&": None, "#": r"\#", "ℓ": r"\ell ", "∗": "*", "⋆": r"\star ", "⋄": r"\diamond ", "□": r"\square ", "⇑": None, "↑": None, "ı": None}
_BLACKBOARD = {"ℕ": "N", "ℤ": "Z", "ℚ": "Q", "ℝ": "R", "ℂ": "C", "ℙ": "P", "ℍ": "H", "𝔸": "A", "𝔽": "F", "𝔾": "G", "𝕜": "k", "𝟙": "1"}
_GREEK = dict(zip("αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩ", """alpha beta gamma delta varepsilon zeta eta theta iota kappa lambda mu
    nu xi pi rho sigma tau upsilon varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega""".split()))
_GREEK |= {"ϕ": "phi", "ϖ": "varpi", "ϵ": "epsilon", "ϑ": "vartheta", "ς": "varsigma"}
_GREEK_NAMES = {n: n for n in "alpha beta gamma delta eta theta kappa lambda mu nu xi pi rho sigma tau phi psi chi omega".split()} | {"lam": "lambda"}
_TOKEN = re.compile(r"\s+|[A-Za-z]+|\d+|.", re.S)


_ACCENTS = {"\u0304": "bar", "\u0305": "bar", "\u0303": "tilde", "\u0302": "hat", "\u0307": "dot", "\u20d7": "vec", "\u030c": "check"}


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
        self.alone = re.fullmatch(r"[_^][*!×+]", text)

    def peek(self, k=0):
        return self.tokens[self.i + k] if self.i + k < len(self.tokens) else ""

    def word(self, w, script):
        if len(w) == 1:
            return w
        if w in _GREEK_NAMES:
            return "\\" + _GREEK_NAMES[w] + " "
        if w == "et":
            return r"\text{ét}"
        if script:
            return rf"\mathrm{{{w}}}"
        if w in _PLAIN:
            return rf"\text{{ {w} }}"
        if w in _WORDS:
            return rf"\operatorname{{{w}}}"
        if len(w) == 2 and w[0] in "RLQ":           # a derived functor, the localization functor
            return w[0] + w[1]
        if w in ("SheafHom", "RSheafHom"):
            return ("R" if w[0] == "R" else "") + r"\mathcal{H}\mathit{om}"
        if w[0] in "RL" and w[1:] in _WORDS:
            return rf"{w[0]}\operatorname{{{w[1:]}}}"
        if re.fullmatch(r"[A-Za-z][A-Z]{1,2}", w):   # a product, as in `M/IM`
            return w
        if len(w) <= 3 and w not in ("fun", "let", "def", "hom", "inv", "app", "map", "obj"):
            return rf"\mathrm{{{w}}}"
        raise _Code

    def group(self):
        """The argument of a `^` or `_`."""
        while self.peek().isspace():
            self.i += 1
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
        value = self.atom(t, True)
        if self.peek() in _ACCENTS:
            self.i += 1
            value = rf"\{_ACCENTS[self.tokens[self.i - 1]]}{{{value}}}"
        return value

    def atom(self, t, script):
        if t.isascii() and t not in "~#%&":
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
        parts = unicodedata.normalize("NFD", t)
        if not found and len(parts) == 2 and parts[0].isascii() and parts[1] in _ACCENTS:
            return rf"\{_ACCENTS[parts[1]]}{{{parts[0]}}}"
        if not found:
            raise _Code
        return found

    def formula(self, script=False, end=""):
        out, used = [], set()               # the scripts that the last symbol carries
        operand = False                     # whether that symbol is an object, not an operation

        def attach(sign, value):
            if not out and self.alone:          # `^*` or `_*` as the name of a functor
                out.append("{}")
            if sign in used or not out and not script or sign == "^" and "'" in used and out[-1] != "'":
                raise _Code
            used.add(sign)
            out.append(f"{sign}{{{value}}}")
        while self.i < len(self.tokens):
            t = self.peek()
            self.i += 1
            if t == end:
                return "".join(out)
            if t == "{" and self.peek() == "}" and self.peek(1) in tuple("^_"):
                self.i += 1
                out.append("{}")
                used = set()
                continue
            if t.isspace():
                after = self.peek()
                if after == "^":
                    continue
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
                body = out[-1][1:] if re.fullmatch("[RLQ][A-Za-z]", out[-1]) else out[-1]
                out[-1] = rf"{out[-1][:-len(body)]}\{_ACCENTS[t]}{{{body}}}"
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


# Lean's notation for a mathematical expression, and that expression.
_ARG = r"([\w𝒜-𝓏𝔄-𝔷₀-₉]+'?|\([^()]*\))"


def _bare(argument):
    return argument[1:-1] if argument.startswith("(") else argument


_NOTATION = [(re.compile(a), b) for a, b in (
    # A name that Lean gives to what the left side already denotes.
    (r"^([^=]+?) :?= (?:Localization|FractionRing|AdicCompletion|SchemeBelow|Triang\b|PrimeSpectrum\.comap|AdjoinPthRoots|internalHom"
     r"|CochainComplex\.mappingCone|\w\.asIdeal|\(\w+Ideal \w\)\.|\w\.commShiftIso 1|[A-Z]\.mapDerivedCategory|MvPolynomial \(Fin)[^=]*$", r"\1"),
    (r"= MvPolynomial \(Fin \w\) \w =", "="),
    (r"^([\w ]+) : (?:Type(?: \w+| \([^()]*\))?)$", r"\1"),
    (r"^(\w) : (ℕ∞?|ℤ|\w\(\w\)|Γ\([^()]*\))$", r"\1 ∈ \2"),
    (r"⥤ Type(?: \w+| \([^()]*\))?$", "→ Set"), (r"^(.*) : ObjectProperty (\w)$", r"\1 ⊆ \2"),
    (r"^(\w) : (\w+) → (?:(?:TopologicalSpace\.)?Opens \w+|\w+\.Opens)$", lambda m: f"({m[1]}_i)_{{i ∈ {m[2] if m[2] != 'ι' else 'I'}}}"),
    (r"\bWithBot ℕ∞", "ℕ ∪ {-∞, ∞}"), (r"\bWithBot ℕ\b", "ℕ ∪ {-∞}"),
    (rf"\bFin {_ARG}", lambda m: f"{{1, …, {_bare(m[1])}}}"),
    (rf"\bMvPolynomial {_ARG} (\w)", lambda m: f"{m[2]}[x_i | i ∈ {_bare(m[1])}]"),
    (rf"\b(?:ringKrullDim|topologicalKrullDim) {_ARG}", lambda m: f"dim({_bare(m[1])})"),
    (rf"\bNat\.card {_ARG}", lambda m: f"|{_bare(m[1])}|"), (rf"\bScheme\.size {_ARG}", lambda m: f"size({_bare(m[1])})"),
    (r"\b([A-Z])\.size\b", r"size(\1)"), (r"([𝔭𝔮]|\b[pq])\.height\b", r"ht(\1)"), (r"\blimit (?=[A-Z]\b)", "lim "),
    (r"\balgebraMap (\w+) (\w+)", r"\1 → \2"), (r"\bAdicCompletion \w (\w)\b", r"\1^{∧}"), (r"\(?\bZMod (\w)\b\)?", r"ℤ/\1"),
    (r"(\([^()]*\)|\w)ᗮ", r"\1^{⊥}"), (r"ᗮ(?=\w|\()", "{}^{⊥}"), (r"∐ ([A-Z])\.obj\b", r"∐_{n} \1(n)"), ("ᑫ", "^{q}"),
    (r"\^([a-z])(?=[A-Z]|if)", r"^{\1}"), (r"\bR\^(?![\w{(*!×+^ ∧])|\bR\^(?= )", "R̂"), (r"∏_\{n : ℕ\}|∐_\{n : ℕ\}", lambda m: m[0].replace(":", "∈")),
    (r"étale", "et"), (r"\\#", "♯"), (r" := ", " = "), (r"(?<=[A-Z)'])~", "^{∼}"),
    (r"\^ ?(\w+) ?\^ ?(\w+)", r"^{\1^\2}"),
    (r"→\+\*|→\*|→\+|→[ₗₐ]\[[^\[\]]*\]", "→"),
    (r"≃\+\*|≃\*|≃\+|≃[ₗₐ]\[[^\[\]]*\]", "≅"),
    (rf"\byoneda\.obj {_ARG}", lambda m: f"h_{{{_bare(m[1])}}}"),
    (rf"\b([A-Z][₀-₉]?'?)\.obj {_ARG}", lambda m: f"{m[1]}({_bare(m[2])})"),
    (rf"\b([A-Z][₀-₉]?'?)\.map {_ARG}", lambda m: f"{m[1]}({_bare(m[2])})"),
    (rf"\bCochainComplex {_ARG} ℤ", lambda m: f"Ch({_bare(m[1])})"),
    (rf"\bDerivedCategory {_ARG}", lambda m: f"D({_bare(m[1])})"),
    (rf"\bModuleCat {_ARG}", lambda m: f"Mod({_bare(m[1])})"),
    (r"\bAddCommGrpCat\b(?!\.)", "Ab"), (r"\bCommRingCat\b(?!\.)", "CRing"),
    (r"\bSet\.range\b", "range"),
    (r"([∏∐⨁∑⋃⋂⨆]) (\w|\(\w, \w\)),", lambda m: f"{m[1]}_{{{m[2].strip('()')}}} "),
    (r"\b([A-Z]) ([ijk])\b(?! ?[=∈:])", r"\1_\2"),
    (r"([₀-₉])_([*!])(?!\w)", lambda m: "_{" + str("₀₁₂₃₄₅₆₇₈₉".index(m[1])) + m[2] + "}"),
    (r"\\(bar|tilde|hat) ?(\w)", lambda m: m[2] + {"bar": "\u0304", "tilde": "\u0303", "hat": "\u0302"}[m[1]]),
    (r"(?<= )\\(?= )", "∖"))]


# What ends an operand of a composition, all of it weaker than composition.
_WEAK = re.compile(r"[=≅≃→⟶⥤⟹⟸⟺⇒⇔↦⊣:,;∈∉⊆⊂≤<>+⊕⊗•|]| - ")


def _composed(code):
    """`code` with Lean's `f ≫ g` and `F ⋙ G`, first map first, written as compositions `g ∘ f`."""
    if "≫" not in code and "⋙" not in code or re.search(r"≫ ?\d", code):
        return code
    out, chain, start, depth = "", [], 0, 0

    def close(end):
        parts = chain + [code[start:end]]
        if len(parts) == 1:
            return parts[0]
        lead, tail = re.match(r"\s*", parts[0])[0], re.search(r"\s*$", parts[-1])[0]
        return lead + " ∘ ".join(p.strip() for p in reversed(parts)) + tail

    i = 0
    while i < len(code):
        c = code[i]
        if c in "([{":
            depth, j = 1, i + 1
            while j < len(code) and depth:
                depth += (code[j] in "([{") - (code[j] in ")]}")
                j += 1
            if depth:
                return code
            inner = _composed(code[i + 1:j - 1])
            code = code[:i + 1] + inner + code[j - 1:]
            i += len(inner) + 2
        elif c in "≫⋙":
            chain.append(code[start:i])
            i = start = i + 1
        elif (m := _WEAK.match(code, i)) and code[i:i + 2] != "|_":
            out += close(i) + m[0]
            chain, i = [], m.end()
            start = i
        else:
            i += 1
    return out + close(len(code))


def formula(code):
    """The TeX of `code`, or `None` if it is Lean code rather than a formula."""
    for pattern, value in _NOTATION:
        code = pattern.sub(value, code)
    code = _composed(code)
    if re.fullmatch(r"\\(?:bar|hat|tilde|underline|mathcal|mathfrak) ?\{?\w\}?|[\w ,()+*^{}=/]+ \\(?:subseteq|in|to|otimes|cong|cap|cup) [\w ,()+*^{}=/]+", code):
        return code
    if re.search(r":=|@|\w\.\w|\.\{|[<{]\||\|_\w+\.|\$|\\|\"|`|::|\b(?:fun|by|Type|Prop|Sort)\b|\(\w+ :|\{\w+ : Type", code):
        return None
    if re.fullmatch(r"[A-Z]?[a-z]{2,}", code) and code not in ("Proj", "Spec", "Hom", "Ext", "Tor", "Pic"):
        return None
    if sum(code.count(c) for c in "([{") != sum(code.count(c) for c in ")]}"):
        return None
    try:
        return re.sub(r"\s+", " ", _Reader(unicodedata.normalize("NFC", code)).formula()).strip() or None
    except _Code:
        return None


def short(code):
    """The TeX of a short name such as `adj` or `phi`, or `None`."""
    if code in _GREEK_NAMES:
        return "\\" + _GREEK_NAMES[code]
    m = re.fullmatch(r"([A-Za-z]{2,3})(\d?)('?)", code)
    return rf"\mathrm{{{m[1]}}}{'_' + m[2] if m[2] else ''}{m[3]}" if m else None
