"""Turns docstrings into HTML: credits removed, Markdown and the TeX of the papers rendered."""
import hashlib
import html
import itertools
import re
import unicodedata

from .formula import formula, short
from .typed import tikzcd

# ---------------------------------------------------------------- credits to the Stacks Project
# They stand in the Lean files and, for the whole site, on the page Attribution.
_T = r"0[0-9A-Z]{3}(?![\w])"
_PART = r"(?:\s*,?\s*(?:\(\w{1,4}\)|(?:part|parts|clause|clauses|item|items|case)\s*\(?\w{1,4}\)?(?:\s*(?:and|,|–|-)\s*\(\w+\))*))*"
_ONE = r"(?:" + (r"(?:(?:[Ss]tacks(?:['’]s?)?|[Pp]roject|[Tt]ags?|Situations?|Propositions?|Lemmas?|Theorems?|Definitions?|"
        r"Equations?|Remarks?|Examples?|Sections?|Descent),?\s+)*(?<![\w.])" + _T + _PART
        + r"|[Ss]tacks(?:\s+[Pp]roject)?,?\s+[A-Z][a-z]+\s+\d+\.\d+(?:\.\d+)*" + _PART) + ")"
_MORE = r"(?:\s*(?:,|;|and|or|, and|with|/|–)\s+(?:[Ss]tacks\s+)?(?:[Tt]ags?\s+)?" + _T + r"\b" + _PART + ")*"
_CITE = r"(?:\[" + _ONE + _MORE + r"[^\]\[]{0,60}\](?:\([^)\s]*\))?|" + _ONE + r"\b" + _MORE + ")" + _PART
_URL = re.compile(r"\[([^\]]*)\]\(https?://stacks\.math[^)]*\)|\\href\{https?://stacks\.math[^}]*\}\{[^}]*\}"
                  r"|<?https?://stacks\.math\S*")
_BRACKETS = re.compile(r"\s*\((?:(?:see|cf\.|compare|this is|by|the|from|also|is|as in|of|i\.e\.)\s+)*" + _CITE
                       + r"[^()]{0,40}\)")
_BARE = re.compile(r"\s*\((?:" + _T + r")(?:(?:,|;| and|,? via| –)\s+" + _T + r")*\)")
_PHRASE = re.compile(
    r",?\s*(?<![\w-])(?:which is |(?:in|with) the (?:sense|notation|setting|situation|terms|form|"
    r"language|vocabulary|proof|statement) (?:of|in)\s+|as (?:in|stated in|defined in|required by|used in)\s+|"
    r"(?:proved|given|stated|recorded|asserted|provided|supplied|described|constructed|defined|required|asked) "
    r"(?:by|in|for)\s+|according to\s+|the proof of\s+|(?:by|from|of|in|see|via|cf\.|following|through|under|"
    r"with|for|at|behind|to|against|after|before|on|and|using|than|between)\s+)(?:the |both )?\x04\d+\x04")
_LEAD = re.compile(r"^(\*\*)?\[?" + _CITE + r"\]?(?:\s*(?:[.:,;]|—|–|-)+\s*|\s*(?=\*\*|\()|\s+(?=[A-Z\x03]))")
_ANY = re.compile(_CITE)
_NAMED = re.compile(r"\b[Tt]he\s+Stacks [Pp]roject\b|\[?StacksProject\]?|\bStacks [Pp]roject\b")
_SENTENCE = re.compile(r"(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!cf\.)\s+(?=[A-Z\x03\x04*𝒪(])")


def _without_labels(text):
    """Removes the TeX labels, such as (`lem:mates`), which only the source needs."""
    label = r"`(?:lem|def|thm|introthm|prop|cor|rmk|rem|remind|ex|sec|setup|eq|conj|not|que|fact)[a-z]*:[\w-]+`"
    many = label + r"(?:(?:,| and|,\s*and)?\s+" + label + ")*"
    text = re.sub(r"\s*\(" + many + r"\)", "", text)
    text = re.sub(r"\(" + many + r"[,;:]\s*", "(", text)
    return re.sub(r"[,;]\s+" + many + r"(?=[,;)])", "", text)


_PREPOSITIONS = ("by By of Of in In from From see See e.g and And or to To with With is as apply Apply Applying applying use Use uses using Using via "
                 "that show prove that shows leverage follow for condition clause gives than Thus then since Since where when also both").split()


def without_credits(text, result=lambda tag, part: None, lost=lambda tag: None):
    """The text with the library's own results in place of those of the Stacks Project, and without TeX labels.

    A citation that only labels a statement goes.  For one that a sentence needs, `result` gives the Markdown that
    stands for it.  A citation without a `result` goes with its preposition or, failing
    that, with its sentence; `lost` is then told the tags.
    """
    def tags(m):
        return ("~" if m[0][0] == "~" else "") + ", ".join(f"[Stacks, Tag {t}]" for t in dict.fromkeys(re.findall(r"\b" + _T, m[0])))
    text, cites = re.subn(r"~?\\cite(?:\[[^\]]*\])?\{(?:[Ss]tacks[^},]*|0\w{3})\}", tags, text)
    text = _without_labels(re.sub(r",\s*StacksProject(?=\})|(?<=\{)StacksProject,\s*", "", text))
    if not re.search(r"[Ss]tacks|\b" + _T, text):
        return text
    code = []

    def stash(m):
        if m[0].startswith(("`@[stacks", "`stacks`")):
            return "@[stacks]"
        if re.search(r"\bstacks 0|^`(?:Tag |Stacks )?" + _T, m[0]) and m[0].count("\n") < 2:
            return "@[stacks]"
        code.append(m[0])
        return f"\x03{len(code) - 1}\x03"
    text = re.sub(r"^```.*?^\s*```|(`+).+?\1|(?<!\\)\$[^$]+\$", stash, text, flags=re.S | re.M)
    paragraphs = [_clean(p, i == 0, result, lost) for i, p in enumerate(re.split(r"\n\s*\n", text))]
    text = "\n\n".join(p for p in paragraphs if p.strip())
    if cites:                               # a citation after the assertion it proves
        text = re.sub(r"(?<=[\w$\x03}])(?<!\b" + r")(?<!\b".join(_PREPOSITIONS) + r")[ ~](\[[A-Z]\w+ [\d.]+\]\([^)\s]*\))(?=[.,;]|\s|$)", r" (\1)", text)
    return re.sub(r"\x03(\d+)\x03", lambda m: _in_code(code[int(m[1])], result), text)


_NUMBER = re.compile(r"(?:(?:Lemma|Theorem|Equation|Proposition|Definition|Section|Situation|Remark|Example)s? )?"
                     r"(?<![\w.,§ ]{2})(?<!\[)\b(\d{2,3}\.\d+\.\d+(?:\.\d+)?)\b(?!\]\(|[^\[\]\n]{0,40}\])", re.I)


def without_numbers(text, result):
    """The text with the library's results in place of printed numbers such as 48.16.1, of which `result` knows some."""
    text = re.sub(r"^(\*\*)?(?:[Tt]his result / |\( ?)?(?:Lemma )?\d{2}\.\d+\.\d+(?:\(\d\))?(?:, this result)?\.?\)?[.:]?(\*\*)?[.:]?\s+(?=[A-Z`])",
                  "", text)

    def place(m):
        value = result(m[1], "")
        return value if value else m[0]
    return _NUMBER.sub(place, text)


# A description repeats that it is about its own result; on the page of that result this says nothing.
_OWN = [(re.compile(a), b) for a, b in (
    (r"\bthe source's this result\b", "the source"),
    (r"^(\*\*)?(?:\([\w, ]+\) (?:and|of) |[Pp]arts? \([\w, ]+\) of |[Cc]lauses? \([\w, ]+\) of )*[Tt]his result(?: \([\w, ]+\))*\s*(?:[.:,;]\s*(\*\*)|(\*\*)\s*[.:,;]?|[.:,;])\s*", ""),
    (r"^(\*\*)?[Pp]arts? \([\w, ]+\) of this result[.:]?\*\*[.:]?\s*", ""),
    (r",?\s+(?:in the (?:sense|form|notation|situation|setting) of|as in|according to|by|from) this result\b", ""),
    (r"\s+(?:of|in|for) this result\b(?!\s+(?:for|at|and|to|is)\b)", ""),
    (r"\s*\(this result\)|,\s+this result(?=[,.;:)])", ""),
    (r"^(\*\*)?This result (for|at|in|on|over|with|when|without)\b", lambda m: (m[1] or "") + "The result " + m[2]),
    (r"\b(Remark|Lemma|Theorem|Definition|Proposition|Example|Equation),? this result\b", r"\1"),
    (r"(?:(?<=[.!?])\s+|^)(?:This is|And|This is also) \*\*this result\)?\*\*\.", ""),
    (r"(?:(?<=[.!?])\s+|^)This is this result(?:[;,:]\s*(\w)|\.)", lambda m: " " + m[1].upper() if m[1] else ""))]


def without_own(text):
    """A cleaned description without its references to its own result."""
    for pattern, value in _OWN:
        text = pattern.sub(value, text)
    text = re.sub(r"\b([Tt])his result\b", r"\1he result", text)
    m = re.match(r"\s*(\*\*)?([a-z])", text)
    return text[:m.start(2)] + m[2].upper() + text[m.end(2):] if m else text


# Words of a sentence on the Lean form, the proof or the source; one that states an assumption is kept all the same.
# Words of a sentence on the Lean form, the proof in Lean or the source, not on the mathematics.
_REMARK = re.compile(r"\b(?:docstring|this file|Mathlib|AxiomMath|Lean|universes?|the\s+(?:library|repository|tree|tag|print|literature)\b|a tag\b"
                     r"|[Tt]he source(?:'s|\s+(?:stat\w+|writes|proves|proof|asserts|words|cites|leaves|calls|says|uses|does|only|asks|gives|requires))"
                     r"|[Nn]ot (?:proved|assumed) here|discharged|caveat|implementation|formali[sz]\w+|elaborat\w+|typeclass|instance argument"
                     r"|declarations?|def-eq|definitional\w*|unconditional\w*|registered|packaged|bundled|encoded|carrier)(?!\w)")
_ASSUMES = re.compile(r"\b(?:[Aa]ssum(?:e|es|ing|ption)|[Ss]uppose|[Pp]rovided|[Uu]nless|[Oo]nly (?:if|when|for)|[Ll]et|[Ii]f|[Tt]hen|[Gg]iven"
                      r"|[Ff]or (?:every|all|each|any))\b")
# A later sentence on what a statement does without, how it is proved or how its source puts it.
_NOTE = re.compile(
    r"\bhypothes(?:is|es)\b.*\b(?:not? (?:\w+ )?(?:needed|used|assumed|made|carried)|automatic|satisfiable|needed|supplied|source)\b"
    r"|^\W*(?:No|Neither|Nothing|Only|Note|There is no|There are no|Without)\b.*\b(?:hypothes[ei]s|used?|needed|assumed|required|assumption|enter|enters|choice)\b"
    r"|^\W*(?:The|Its|Their|These|Those|As the|Both|All|That|This|The (?:two|three|four|only|other|missing|standing|remaining)) (?:\S+ ){0,3}?hypothes[ei]s\b(?! (?:is|are) (?!those|exactly|the |clause|weaker|on |not ))"
    r"|^\W*(?:The|This|That) (?:(?:same|whole|proof's|only) )?(?:argument|proof|convention|route|instances?|coproducts?|resolution is the one of the proof)\b"
    r"|^\W*(?:The )?(?:source|instances?|quasi-coproducts?)\b(?! (?:map|morphism|and target|of|is a|object|fibre|remains))"
    r"|^\W*(?:This|It|That) (?:(?:also )?follows from|is (?:also )?the (?:form|sentence|leg|hypothesis|shape|case in which)|definition is meaningful"
    r"|(?:predicate|statement|construction) (?:requires|is made|holds for every model|uses))"
    r"|\b(?:is|are) (?:not |\*not\* )?proved here\b|\bin this development\b|\bmodule documentation\b|\bsheafification instances?\b"
    r"|\b(?:is|are) (?:spelled|recorded|stated) (?:as|by|in the|out in|out inline|internally|additively|for an arbitrary|through|separately)\b"
    r"|^\W*(?:As for .*, )?[A-Z][A-Za-z]{1,6}\d\d[a-z]?(?:'s hypotheses| defines| states| assumes)\b|^\W*It takes\b.*\bas hypotheses\b|\bthe(?: source)? proof\b|\bso this is (?:an? |the |\*\*|\[)|^\W*This is (?:the |an? )?(?:instance of )?\[|\bthe forms? to cite\b|\bso the statement (?:covers|is independent|applies)\b|\bspecified by (?:its|their) universal")
_FOLLOWS = re.compile(r"\W*(?:It|This|These|Hence|So|Here|Both|That|They|Thus|Therefore|But|Its|Accordingly|Consequently)\b")
_SPAN = re.compile(r"(?<!`)`([^`]+)`(?!`)")


def is_code(span):
    """Whether a code span is Lean code and not a formula or a symbol."""
    code = " ".join(span.strip("`").split())
    if re.fullmatch(r"h[a-su-z]|let|inv|hom|fun|def|app|map|obj|[a-z]{3,}(?:_[a-z]{3,})+", code):
        return True
    return not re.fullmatch(r"[A-Za-z]{1,3}\d?'?", code) and not formula(code)


# The number that the opening of a description gives its part of a longer result, and what it says of its generality.
_NTH = (r"(?:[Tt]he )?(?:[Ff]irst|[Ss]econd|[Tt]hird|[Ff]ourth|[Ll]ast|[Ff]inal|[Mm]ain|[Cc]oncluding) "
        r"(?:assertion|conclusion|clause|claim|statement|part|condition|inclusion|identification|consequence|global consequence)")
_PIECE = r"\(?(?:\d|[ivx]{1,4}|[a-h])\)?"
_WHICH = (r"(?:" + _NTH + r"|(?:[Ss]tatement|[Pp]art|[Cc]lause|[Cc]ase|[Cc]ondition|[Ii]tem|[Aa]ssertion|[Cc]onclusion)s? " + _PIECE
          + r"(?:(?:,| and|, and| iff| implies| ⇔)(?: (?:part|clause|condition|statement))? " + _PIECE + r")*|\"?[Mm]oreover\"?|[Ee]quivalence of \(\w+\) and \(\w+\)|\(\w+\) (?:⟹|⇒|⟺|⇔) \(\w+\)|[Rr]egular sequence case)"
          r"(?:, (?:a part of the correctness|part|first half|second half|affine-local form|the descent step))?")
_OPENINGS = [(re.compile(a, re.S), b) for a, b in (
    (r"^(\*\*)?\(?" + _WHICH + r"\)?(?:[.:,]?\*\*[.:,]?|[.:]?\)[.:]|[.:](?=\s))\s*(?=(\S))",
     lambda m: "" if not m[1] or m[0].rstrip(" \n.:,").endswith("**") else "**"),
    (r"^— the clause labelled the result: ", ""),
    (r"^(\*\*)?The result(?: at (?:an arbitrary(?: chosen)?|the locally small) model[^.:*]*(?:[.:]\*\*[.:]?|\*\*[.:]?|:)\s*)", r""),
    (r"^(\*\*)?The result (?=(?:for|over|on|at|along|as|in|when|globally)\b[^*]*\*\*)", r"\1"),
    (r"^\*\*(?:With no (?:\w+ )?hypothesis|The result(?: and| with)\b[^*]*(?:hypothesis|spelled)\b[^*]*|The coherence, proved)\.?\*\*[.:]?\s*", ""),
    (r"\s*INFORMAL ARGUMENT.*$", ""))]


def _opened(text):
    """A description without the number of its part at its opening."""
    for pattern, value in _OPENINGS:
        text = pattern.sub(value, text, count=1)
    m = re.match(r"(\*\*)?([a-z])", text)
    return text[:m.start(2)] + m[2].upper() + text[m.end(2):] if m else text


def _without_asides(text):
    """The text without the brackets that name Lean code or say how something is written in Lean."""
    out, i = "", 0
    while i < len(text):
        if text[i] == "`":
            j = text.find("`", i + 1)
            j = len(text) if j < 0 else j + 1
        elif text[i] == "(" and (i == 0 or text[i - 1] in " \n"):
            depth, j = 0, i
            while j < len(text):
                if text[j] == "`" and text.find("`", j + 1) > 0:
                    j = text.find("`", j + 1)
                depth += (text[j] == "(") - (text[j] == ")")
                j += 1
                if not depth:
                    break
            inner = text[i:j]
            if not depth and (any(is_code(x) or re.fullmatch(r"h[a-z]{1,2}|cut|diag:\S*", x) for x in _SPAN.findall(inner)) or _REMARK.search(inner)):
                out = out.rstrip()
                i = j
                continue
        else:
            j = i + 1
        out += text[i:j]
        i = j
    return out


def typeset(note):
    """A note with its symbols set as formulas."""
    def word(m):
        w, ends = m[0], ""
        lead = "(" if w.startswith("(") and w.count("(") > w.count(")") or re.fullmatch(r"\([^()]*\)", w) else ""
        w = w[len(lead):]
        while w and (w[-1] in ",.;" or w[-1] == ")" and w.count(")") > w.count("(")):
            w, ends = w[:-1], w[-1] + ends
        return f"{lead}${tex}${ends}" if re.search(r"[_^₀-₉⟨⊗∘×𝐑𝒪]|^[B-Z]$", w) and (tex := formula(w)) else m[0]
    return re.sub(r"\(?[^\s()]+\((?:[^()]|\([^()]*\))*\)\S*|\S+", word, note)


def is_plain(text):
    """Whether a text neither names Lean code nor speaks of the formalization."""
    return not any(map(is_code, _SPAN.findall(re.sub(r"\$[^$]+\$", "", text)))) and not _REMARK.search(text)


# What a clause that names Lean code can lose without loss for the reader.
_CLAUSES = [re.compile(a) for a in (
    r",? (?:by|via|see|namely|written|denoted|called) (?:(?:Mathlib|AxiomMath)'s )?`([^`]+)`(?=[.,;:])",
    r"(?<=\w),? `([^`\s]+)`,(?= )")]


def _plain(sentence):
    for pattern in _CLAUSES:
        sentence = pattern.sub(lambda m: "" if is_code(m[1]) else m[0], sentence)
    sentence = re.sub(r",? (?:indexed by a type )?(?:in|at) (?:an arbitrary|any) (?:index )?universe\b(?: `\w`)?,?", "", sentence)
    sentence = re.sub(r",? \bunconditionally\b(?=[:.,* ])", "", sentence)
    sentence = re.sub(r", where the source statement is quoted(?:,|(?=\.))", "", sentence)
    sentence = re.sub(r",? (?:and )?with no (?:\w+ )?hypothes[ei]s\b(?: at all| beyond [^.,;:*()]*| on [^.,;:*()]*)?,?(?=[.:;* ])", "", sentence)
    return re.sub(r"\b(?:Mathlib|AxiomMath)'s (?=\[)", "", sentence)


_LINK = re.compile(r"\[((?:[^\[\]]|\[[^\]]*\])*)\]\([^)\s]*\)")


def key(sentence):
    """The key of a sentence in `sentences.tsv`, which does not depend on where its links lead."""
    count = itertools.count(1)
    plain = _LINK.sub(lambda m: f"[#{next(count)}]", sentence)
    return hashlib.sha1(" ".join(plain.split()).encode()).hexdigest()[:10]


def _rewritten(sentence, table):
    """What `table` has for a sentence, with the links of the sentence; `None` if it has nothing."""
    value = table.get(key(sentence))
    if value is None:
        return None
    links = [m[0] for m in _LINK.finditer(sentence)]
    return re.sub(r"\[#(\d+)\]", lambda m: links[int(m[1]) - 1], value).replace("\\n", "\n")


def _once(text):
    """The text without words typed twice."""
    return re.sub(r"\b(the|an?|of|for|in|then|and|from|to|is|with)(\s+)\1\b(?![`'’-])", r"\1", text)


def statement(text, table={}):
    """A cleaned description in plain mathematics, and the sentences that could not be put so.

    A sentence on the Lean form or the proof in Lean is left out.  One that states an assumption, or is the first one,
    and cannot be read without its Lean code is replaced by what `table` has for it, else goes into the second part.
    """
    text = _opened(_without_asides(text).strip())
    kept, unclear, remark = [], [], False
    for n, paragraph in enumerate(re.split(r"\n\s*\n", text)):
        if not paragraph.strip():
            continue
        if paragraph.lstrip().startswith("#"):
            remark = True
            continue
        hidden = []

        def stash(m):
            hidden.append(m[0])
            return f"\x05{len(hidden) - 1}\x05"

        def shown(s):
            while "\x05" in s:
                s = re.sub(r"\x05(\d+)\x05", lambda m: hidden[int(m[1])], s)
            return s
        body = re.sub(r"^```.*?^\s*```|(`+).+?\1|(?<!\\)\$[^$]+\$|\[[^\]]*\]\([^)\s]*\)", stash, paragraph, flags=re.S | re.M)
        body = re.sub(r"\*\*.+?\*\*", stash, body, flags=re.S)
        whole = re.search(r"^\s*(?:[*+-]|\d+[.)]|\(\w+\)) ", body, re.M) or "```" in paragraph
        sentences = [body] if whole else re.split(r"(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!cf\.)\s+(?=[A-Z\x05(])", body)
        keep = []
        for i, sentence in enumerate(sentences):
            full = _plain(shown(sentence))
            lean = any(map(is_code, _SPAN.findall(full))) or bool(_REMARK.search(full))
            if whole and remark or remark and _FOLLOWS.match(full) and not _ASSUMES.search(full):
                continue
            if (kept or keep) and not whole and _NOTE.search(full) and key(full) not in table:
                remark = True
                continue
            remark = lean
            known = _rewritten(full, table) if lean else full
            if known is not None:
                keep += [known] if known else []
            elif not (kept or keep or unclear) or len("".join(kept + keep)) < 40 and not _FOLLOWS.match(full) or _ASSUMES.search(full) or whole:
                unclear.append(full)
        if keep:
            kept.append(" ".join(keep))
    kept = [_once(p) for p in kept]
    said = "\n\n".join(p if p.count("**") % 2 == 0 else p.replace("**", "") for p in kept)
    return said[:1].upper() + said[1:], unclear


def opening(text):
    """The first sentence of a text; formulas and links are not cut."""
    first = re.split(r"\n\s*\n", re.sub(r"\s*^```.*?^\s*```\s*", " … ", text.strip(), flags=re.S | re.M))[0]
    for m in re.finditer(r"[.!?](?<!e\.g\.)(?<!i\.e\.)(?<!cf\.)(?<!resp\.)(?=\s+[A-Z`$\\*])", first):
        before = first[:m.start()]
        if (before.count("`") % 2 == 0 and before.count("$") % 2 == 0 and before.count("**") % 2 == 0
                and before.count("[") == before.count("]") and before.count("{") == before.count("}")):
            return first[:m.end()]
    return first


_SIZE = re.compile(r",? (?:(?:at|in|above|below|with|under|for|across|over|on|whose|when|does)\b(?:(?!\b(?:at|in|above|with|across)\b)[^,])*"
                   r"\buniverses?\b.*|unconditionally|discharged|packaged)$")
_VAGUE = re.compile(r"\b(?:Basic|Defs|General|Packaged|Model|Shrink)$")


def title(text, path):
    """A file's title in plain mathematics and without credits; its name in words if there is none."""
    text = re.sub(r"^\W+(?=\w)(?<![`$(\[])", "", _plain(without_credits(text))).strip().rstrip(".")
    if _SIZE.search(text):
        text = re.sub(r",? (?:for rings|whose sites live|(?:on|for) a site with objects|indexed|with the base and the \w+)$", "",
                      _SIZE.sub("", text))
    text = _once(text)
    if len(text) < 4 or not is_plain(text):
        folders = path.split("/")
        name = re.sub(r"(?:Universes?(?:Lift|Change|Transport)?|U[Ll]ift|UnivLE)(?=[A-Z]|$)", "", folders[-1])
        name = _VAGUE.sub("", re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)).strip() or folders[-2]
        text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
        text = " ".join(w if re.fullmatch(r"[A-Z]{2,}\w*|[A-Z]", w) else w.lower() for w in text.split())
    return text if text[0] in "`$" else text[0].upper() + text[1:]


def _clean(p, first, result, lost):
    p = _URL.sub(lambda m: m[1] if m[1] and not re.search(_T, m[1]) and "acks" not in m[1] else m[1] or "", p)
    p = re.sub(r",?\s+in the sense of (?:" + _NAMED.pattern + r")(?!\s+(?:and|or)\b)", "", p)
    p = _BARE.sub("", _BRACKETS.sub("", p))
    p = re.sub(r"(?:(?<=[.!?])\s+|^)(?:[^.!?]|\.(?=\S))*(?:@\[stacks|\b[Ss]tacks (?:attribute|tag|label)s?\b(?!\s+`?0))(?:[^.!?]|\.(?=\S))*(?:[.!?](?=\s|$)|$)", "", p)
    p = re.sub(r"\b[Pp]art \((\w+)\)(?= of " + _CITE + ")", r"part (\1)", p)
    q = _LEAD.sub(lambda m: m[1] or "", p.lstrip())
    if q != p.lstrip():                     # the label opened a bold phrase: close or drop it
        p = re.sub(r"^\*\*\s*\*\*\s*[.:,]?\s*", "", q)
        p = re.sub(r"^\*\*\s+", "**", p)
        head = re.match(r"\*\*(.+?)\*\*", p, re.S)
        if head and re.fullmatch(r"\W*", head[1]):
            p = p[head.end():].lstrip()
    found, cited = [], []

    def stand_in(m):
        """The results that stand for the citation, as one token; `None` if there are none."""
        values, tags = [], list(re.finditer(r"(?<![\w.])" + _T + "(" + _PART + ")", m[0]))
        for t in tags:
            part = re.search(r"\((\w{1,4})\)|\b(?:part|clause|item|case)s? (\w+)", t[1] if len(tags) > 1 else m[0][t.start():])
            value = result(t[0][:4], (part[1] or part[2]) if part else "")
            if value and value not in values:
                values.append(value)
        cited.append(re.findall(r"(?<![\w.])" + _T, m[0]))
        found.append((", ".join(values[:-1]) + " and " + values[-1] if len(values) > 1 else values[0]) if values else None)
        return f"\x04{len(found) - 1}\x04"
    p = _ANY.sub(stand_in, p)
    if None in found or _NAMED.search(p):
        def missing(s):
            return [int(i) for i in re.findall(r"\x04(\d+)\x04", s) if found[int(i)] is None]
        p = _PHRASE.sub(lambda m: "" if missing(m[0]) else m[0], p)
        for i in missing(p):
            for tag in cited[i]:
                lost(tag)
        p = " ".join(_NAMED.sub("the literature", s) for i, s in enumerate(_SENTENCE.split(p)) if not missing(s)
                     and not (_NAMED.search(s) and i and not _states(s)))
    p = re.sub(r"(\b(?:[Tt]he|[Aa]n?|[Bb]oth|[Ii]ts)\s+)?(?:\b[Tt]ags?\s+)?\x04(\d+)\x04",
               lambda m: _place(m, p, found[int(m[2])]), p)
    p = re.sub(r"\s*\((?:Lemma|Proposition|Theorem|Section) \d+\.\d+\.\d+\)", "", p)
    p = re.sub(r"AxiomMath/Stacks(['’])?", lambda m: "AxiomMath" + ("'s" if m[1] else ""), p)
    p = re.sub(r"\b[Tt]he terminology is that of Stacks and of\b", "The terminology is that of", p)
    p = re.sub(r"\s?/?\bStacks(?:-Project|['’]s?)?(?=[\s,.;:)\[])", "", p)
    p = re.sub(r"\*\*\s*[.:,;]*\s*\*\*", "", p)
    p = re.sub(r"\b(Theorem|Lemma|Definition|Proposition|Corollary|Remark|Example)s? (?=\[\1 )", "", p)
    p = re.sub(r"^(\*\*)?['’]s ", r"\1The ", p)
    p = re.sub(r"[ \t]+([,.;)])", r"\1", re.sub(r"\(\s*[,;.]?\s*\)|\[\s*[,;.]?\s*\]", "", p))
    p = re.sub(r"([,;:])\s*([.;:])", r"\2", p)
    p = p.strip("\n")
    lead = re.match(r"\s*(\*\*)?([a-z])", p) if first else None
    if lead:
        p = p[:lead.start(2)] + lead[2].upper() + p[lead.end(2):]
    return p


def _in_code(code, result):
    def name(m):
        value = result(m[1], "")
        return re.sub(r"^\[`?(.*?)`?\]\(.*\)$", r"\1", value) if value else m[0]
    code = re.sub(r"\[?\bStacks(?: Project)?,\s*(?:Tag )?(0[0-9A-Z]{3})\b\]?", name, code)
    code = re.sub(r"StacksFrontier[/.]", "", code)
    code = re.sub(r"\(Tag 0\w{3}[^)]*\)|(?:of )?\bTag 0\w{3}\b", lambda m: " " * len(m[0]), code)
    code = re.sub(r"\s*(?:(?:of|by) )?(?:\(Stacks 0\w{3}[^)]*\)|\bStacks 0\w{3})", "", code)
    return re.sub(r"(?<![\w.:/_])(0[0-9][0-9A-Z]*[A-Z][0-9A-Z]*)(?<=\b\w{4})\b(?!\.\w)", name, code)


def _place(m, text, value):
    """`value` at the place `m` of `text`: with one article, and a capital at the start of a sentence."""
    article, before = m[1] or "", text[:m.start()].rstrip(" \n*")
    starts = not before or before[-1] in ".!?"
    if article and not re.match(r"\[?(?:the|an?|this) ", value):
        article = ""
    if article:
        value, article = re.sub(r"^(\[?)(?:the|an?|this) ", r"\1", value), article
    whole = article + value
    return re.sub(r"^(\[?)([a-z])", lambda x: x[1] + x[2].upper(), whole) if starts else whole


def _states(sentence):
    """Whether a sentence introduces objects or assumptions, so that it must stay."""
    return bool(re.match(r"\W*(?:Let|Suppose|Assume|If|For|Given|Then|There|Every|Any|Consider)\b", sentence)
                or re.search(r"\b(?:hypothes[ie]s|assum\w+|require\w*|unless|only if|equivalent\w*|if and only)\b", sentence))


# ---------------------------------------------------------------- the TeX of the papers
_TEXT_MACROS = {"textbf": "b", "emph": "em", "textit": "em", "textsl": "em", "underline": "u"}


def _group(s, i):
    """The end of the brace group that opens at `i`."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "\\":
            continue
        depth += (s[j] == "{") - (s[j] == "}")
        if not depth:
            return j
    return len(s) - 1


def printed(tex):
    """The text of a printed proof, with the commands that only set the page replaced."""
    tex = re.sub(r"\\hfill\b|\\footref\{[^}]*\}|\\(?:qedhere|centering)\b", "", tex)
    tex = re.sub(r"\\footnote(?:text)?\s*\{", r"\\footnote{", tex)
    while (i := tex.find("\\footnote{")) >= 0:
        end = _group(tex, i + 9)
        tex = f"{tex[:i]} ({tex[i + 10:end].strip().rstrip('.')}){tex[end + 1:]}"
    tex = re.sub(r"\\textsuperscript\{\\textsf\{(\w+)\}\}", r"$^{\\mathsf{\1}}$", tex)
    tex = re.sub(r"\\\'\{?e\}?", "é", tex.replace("\\S ", "§").replace("\\S~", "§"))
    tex = re.sub(r"``(.*?)\'\'", "“\\1”", tex, flags=re.S)
    return re.sub(r"`([^`]*?)\'", "‘\\1’", tex, flags=re.S)


def _reason(m):
    """A reason beside a formula without its links and, if it names a numbered result, without what it describes in words."""
    said = re.split(r", (?=\[?(?:the|a|an) )", m[0])
    if re.search(r"\d\]", said[0]) and len(said) > 1:
        m0 = said[0] + (")}" if said[0].count("(") > said[0].count(")") else "}")
    else:
        m0 = m[0]
    return re.sub(r"\[([^\[\]]+)\]\((?:/|https?:)[^)\s]*\)", r"\1", m0)


class Renderer:
    """Renders text; `cite`, `declaration` and `place` give the links of a source, a Lean name and a label of a paper."""

    def __init__(self, cite, declaration, numbers, link=lambda url: url if url.startswith("http") else None,
                 place=lambda key, label: None, cited=None):
        self.cite, self.declaration, self.numbers, self.link, self.place = cite, declaration, numbers, link, place
        self.cited = cited or {}

    def render(self, text, tex=False, key=None):
        keep = []

        def stash(value):
            keep.append(value)
            return f"\x00{len(keep) - 1}\x00"

        text = re.sub(r"^```\w*\n(.*?)^\s*```\s*$", lambda m: "\n\n" + stash(
            self._typed(m[1])) + "\n\n", text, flags=re.S | re.M)
        text = re.sub(r"(`+)(.+?)\1", lambda m: stash(self._code(m[2])), text, flags=re.S)
        text = re.sub(r"\\begin\{(displaymath|equation|align|gather|multline)(\*?)\}(.*?)\\end\{\1\2\}",
                      lambda m: "\n\n" + stash(self._display(m[3], m[1], key)) + "\n\n", text, flags=re.S)
        text = re.sub(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]", lambda m: "\n\n" + stash(
            self._display(m[1] or m[2], "")) + "\n\n", text, flags=re.S)
        text = re.sub(r"(?<!\\)\$((?:\\text\w*\{(?:[^{}$]|\$[^$]*\$)*\}|[^$])+?)\$|\\\((.+?)\\\)", lambda m: stash(
            '<span class="m">' + html.escape(_math(self._numbered(m[1] or m[2], key))) + "</span>"), text, flags=re.S)
        if tex or re.search(r"\\(?:textbf|emph|Cref|cref|cite|begin|item)\b", text):
            text = self._tex(text, key)
        text = html.escape(text, quote=False)
        text = re.sub(r"\x01(\w+)\x01(.*?)\x01/\1\x01", r"<\1>\2</\1>", text, flags=re.S)
        blocks = "".join(self._block(b) for b in re.split(r"\n\s*\n", text) if b.strip())
        while "\x00" in blocks:
            blocks = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m[1])], blocks)
        # A short formula keeps the punctuation that follows it on its line.
        blocks = re.sub(r'(<span class="m">[^<]{1,60}</span>)([.,;:)]+)', r'<span class="k">\1\2</span>', blocks)
        return re.sub(r"<p>(<div class=\"M\".*?</div>|<pre>.*?</pre>)</p>", r"\1", blocks, flags=re.S)

    def inline(self, text, tex=False, key=None):
        return re.sub(r"^<p>|</p>$", "", self.render(" ".join(text.split()), tex=tex, key=key))

    def _code(self, code):
        code = " ".join(code.split())
        link = self.declaration(code)
        if tex := formula(code) or short(code):
            shown = f'<span class="m">{html.escape(tex)}</span>'
            return f'<a href="{link}">{shown}</a>' if link else shown
        body = f"<code>{html.escape(code)}</code>"
        return f'<a href="{link}">{body}</a>' if link else body

    def _typed(self, block):
        """A block typed with letters: a commutative diagram or a formula, else as it stands."""
        from .diagram import diagram
        if drawn := tikzcd(block):
            return diagram(drawn)
        shown = formula(block.strip().rstrip(" :.,")) if "\n" not in block.strip() else None
        return f'<div class="M">{html.escape(shown)}</div>' if shown else f"<pre>{html.escape(block.rstrip())}</pre>"

    def _display(self, body, env, key=None):
        label = re.search(r"\\label(?:\[[^\]]*\])?\{([^}]*)\}", body)
        kind, number = self.numbers.get((key, label[1]), ("", "")) if label else ("", "")
        tag = f'<span class="tag">{number}</span>' if kind == "Equation" else ""
        body = self._numbered(re.sub(r"\\label(?:\[[^\]]*\])?\{[^}]*\}", "", body).strip(), key)
        if "tikzcd" in body:
            from .diagram import diagram
            return f'<div class="numbered">{diagram(body)}{tag}</div>' if tag else diagram(body)
        if env in ("align", "gather", "multline"):
            inner = "aligned" if env == "align" else "gathered"
            body = f"\\begin{{{inner}}}{body}\\end{{{inner}}}"
        return '<div class="M">' + html.escape(_math(body) + (f"\\tag{{{number[1:-1]}}}" if tag else "")) + "</div>"

    def _cites(self, m, key):
        """A citation of a manuscript in brackets."""
        keys = [self.cited.get((key, k.strip()), k.strip()) for k in m[2].split(",")]
        return "[" + "; ".join(keys) + (", " + m[1] if m[1] else "") + "]"

    def _numbered(self, formula, key):
        """The formula with its references and citations as text."""
        def reference(m):
            number = (self.numbers.get((key, m[2])) or ("", ""))
            return "\\text{" + (f"({number[1].split()[-1].strip('()')})" if m[1] == "eqref" and number[1] else " ".join(number)) + "}"
        formula = re.sub(r"\\(eqref|[Cc]ref)\{([^}]*)\}", reference, formula)
        formula = re.sub(r"\\cite(?:\[([^\]]*)\])?\{([^}]*)\}", lambda m: f"\\text{{{self._cites(m, key)}}}", formula)
        return re.sub(r"\\(?:textrm|text|mbox)\{[^{}]*\]\((?:/|https?:)[^{}]*\}", _reason, formula)

    def _tex(self, s, key):
        s = re.sub(r"\\label(?:\[[^\]]*\])?\{[^}]*\}", "", s)
        s = re.sub(r"\\begin\{(?:enumerate|itemize)\}(?:\[[^\]]*\])?|\\end\{(?:enumerate|itemize)\}", "\n\n", s)
        s = re.sub(r"\\item\s*(?:\[([^\]]*)\])?\s*", lambda m: "\n* " + (m[1] + " " if m[1] else ""), s)

        def reference(m):
            shown = []
            for label in (l.strip() for l in m[2].split(",")):
                n = self.numbers.get((key, label))
                if m[1] == "eqref":
                    shown.append(f"({n[1].split()[-1].strip('()')})" if n else "the condition above")
                    continue
                name, url = f"{n[0]} {n[1]}" if n else "the result cited there", self.place(key, label)
                shown.append(f"[{name}]({url})" if url else name)
            return " and ".join(shown).replace(")the condition above", ")")
        s = re.sub(r"\\(Cref|cref|eqref|ref|autoref)\{([^}]*)\}", reference, s)
        s = s.replace(")the condition above", ")")
        s = re.sub(r"\\cite(?:\[([^\]]*)\])?\{([^}]*)\}",
                   lambda m: self._cites(m, key), s)
        s = re.sub(r"\\footnote\{", "\\\\emph{", s)
        for macro, tag in _TEXT_MACROS.items():
            while (i := s.find("\\" + macro + "{")) >= 0:
                a = i + len(macro) + 1
                b = _group(s, a)
                s = s[:i] + f"\x01{tag}\x01" + s[a + 1:b] + f"\x01/{tag}\x01" + s[b + 1:]
        s = re.sub(r'\\"\{?([aeiouAEIOU])\}?', lambda m: m[1] + "\u0308", s).replace("\\&", "&").replace(".\\ ", ". ")
        s = unicodedata.normalize("NFC", s).replace("~", " ").replace("``", "“").replace("''", "”").replace("\\ ", " ")
        return re.sub(r"\\(?:noindent|medskip|smallskip|par|quad|,|;|!)", " ", s).replace("--", "–")

    def _block(self, b):
        lines = b.strip("\n").split("\n")
        m = re.match(r"\s*#+\s+(.*)", lines[0])
        if m:
            rest = "\n".join(lines[1:])
            return f"<h4>{self._spans(m[1])}</h4>" + (self._block(rest) if rest.strip() else "")
        if lines[0].lstrip().startswith("|") and len(lines) > 1:
            return self._table(lines)
        items, before = [], []
        for line in lines:
            bullet = re.match(r"\s*(?:[*+-]|(\d+)[.)]|\((\d+|[ivx]+|[a-h])\))\s+(?![⇔⇒⇐⟹⟺]|(?:and|or|implies) )(.*)", line)
            if bullet and (not bullet[2] or items or line is lines[0]):
                items.append([bullet[1] or bullet[2], bullet[2] is not None, bullet[3]])
            elif items:
                items[-1][2] += " " + line.strip()
            else:
                before.append(line.strip())
        out = f"<p>{self._spans(' '.join(before))}</p>" if before else ""
        if items:
            if all(i[0] is None for i in items):
                out += "<ul>" + "".join(f"<li>{self._spans(i[2])}</li>" for i in items) + "</ul>"
            else:
                out += '<ul class="n">' + "".join(
                    f"<li><span>{f'({i[0]})' if i[1] else (i[0] + '.' if i[0] else '–')}</span>"
                    f" {self._spans(i[2])}</li>" for i in items) + "</ul>"
        return out

    def _spans(self, s):
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s, flags=re.S)
        s = re.sub(r"(?<![\w*])\*([^\s*][^*]*?)\*(?![\w*])", r"<em>\1</em>", s)
        s = re.sub(r"(?<![\w_])_([^\s_][^_]*?)_(?![\w_])", r"<em>\1</em>", s)
        s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", self._link, s)
        s = re.sub(r"&lt;(https?://[^&\s]+)&gt;", r'<a href="\1">\1</a>', s)
        return re.sub(r"\[([A-Z]\w*\d\d\w?)((?:,[^\[\]]*)?)\]", self._citation, s)

    def _link(self, m):
        url = self.link(m[2])
        return f'<a href="{html.escape(url)}">{m[1]}</a>' if url else m[1]

    def _table(self, lines):
        rows = [[c.strip() for c in re.split(r"(?<!\\)\|", l.strip().strip("|"))] for l in lines]
        def row(cells, tag):
            return "<tr>" + "".join(f"<{tag}>{self._spans(c)}</{tag}>" for c in cells) + "</tr>"
        return ("<div class=\"scroll\"><table>" + row(rows[0], "th")
                + "".join(row(r, "td") for r in rows[2:]) + "</table></div>")

    def _citation(self, m):
        link = self.cite(m[1])
        return f'[<a href="{link}">{m[1]}</a>{m[2]}]' if link else m[0]


def _math(s):
    """Replaces what KaTeX does not know."""
    s = " ".join(s.split())
    s = re.sub(r"\\(?:label)(?:\[[^\]]*\])?\{[^}]*\}", "", s)
    s = re.sub(r"\\operatorname\{\\mathbb\{R\}", r"\\operatorname{\\mathbf{R}", s)
    s = re.sub(r"\\Hom(?![a-zA-Z])", r"\\operatorname{Hom}", s)
    s = re.sub(r"\\eqref\{[^}]*?(\d+)\}", r"(\1)", s)
    s = s.replace("\\colonequals", "\\coloneqq").replace("\\mathit ", "\\mathit ")
    return s


_NEEDS = ("by of in that with from to than under on for as apply applying applies use uses using and or see is are then invoking "
          "combining recall via hence thus since because if when where while but both like compare also exactly therefore moreover "
          "satisfies satisfy proves prove shows show gives give reproduces generalizes extends implies them it").split()


def in_words(before, words):
    """`words`, in place of a citation, as the sentence around them needs them: with a capital at its beginning, and in brackets
    where the citation only stood behind a word."""
    before = re.sub(r"<[^>]*>", "", before[-400:].replace("</p>", "\n").replace("<p>", "\n")).replace("\xa0", " ")
    if not before.strip() or before[-1:] == "\n" or re.search(r"(?<!e\.g)(?<!i\.e)(?<!cf)[.:] ?$", before):
        return words[:1].upper() + words[1:]
    last = re.search(r"([\w)\]}]+)\s*$", before)
    by = "by " if words.startswith("the theorem ") else ""
    if before.endswith("("):
        return by + words
    return f"({by}{words})" if last and last[1].lower() not in _NEEDS else words


_CITED = (r'<a href="(?:/|https://leanprover)[^"]*"[^>]*>(?:the [^<]*(?:<(?!/a>)[^<]*)*|(?:Theorem|Lemma|Proposition|Corollary|Definition'
          r'|Remark|Example|Instance|Setup|Construction|Notation|Reminder) [\d.]+(?:\(\w+\))?)</a>')
_BARE = re.compile(rf"[ \n\u00a0]({_CITED}(?:(?:,|,? and) {_CITED})*)(</p>|</li>|[.,;:)]| \w|\s*$)")
_LIST = rf"{_CITED}(?:(?:,|,? and) {_CITED})*"
_SPLIT = re.compile(rf"\(({_LIST})\), ({_LIST})(?=[.,;)])")
_SPLIT_WORDS = re.compile(r"\((by the theorem that [^()<]*)\), (the theorem that [^()<]*)(?=[.,])")
_THINGS = ("isomorphism functor equivalence map morphism adjunction condition class bijection sequence bifunctor bifunctors "
           "homomorphism transformation notion construction complex module square predicate").split()
_TAKES = ("assume consider check leverage abbreviates at which so here whereas behind through reads makes what form spelling along compare gluing over following proving "
          "only between without within after before up into onto against not does do be being has have had need needs require requires "
          "combine combines see. cf also again now next let this that these those its their his where namely i.e e.g").split()


def cited(page):
    """A page on which a citation that only stands behind a word is in brackets, or is joined to the thing that it defines."""
    page = _SPLIT_WORDS.sub(r"(\1, and \2)", _SPLIT.sub(r"(\1, \2)", page))
    return _BARE.sub(lambda m: _join(page, m) + m[2], page)


def _join(page, m):
    cite, after = m[1], m[2]
    plain = m[0][:len(m[0]) - len(after)]
    before = re.sub(r"</?(?:p|div|li|ol|ul|h\d|article|section|table|tr|td)\b[^>]*>", "\n", page[max(0, m.start() - 700):m.start()])
    before = html.unescape(re.sub(r"<[^>]*>", "", re.sub(r"^[^<]*>", "", before)))
    last = re.search(r"(?:(\w+)\s+)?(\w+|[)\]}])$", before)
    if not last:
        return plain
    article, word, named = (last[1] or "").lower(), last[2].lower(), not re.search(r">the ", cite)
    if named and word in ("a", "an", "the", "constant"):
        return plain
    if named and word in _THINGS and article in ("the", "this", "that") and after not in ("</p>", "."):
        return f" of {cite}"
    if word in _NEEDS or word in _TAKES or after.startswith(" "):
        return plain
    return f", {cite}" if after == ")" else f" ({cite})"
