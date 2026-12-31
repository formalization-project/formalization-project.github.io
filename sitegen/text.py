"""Turns docstrings into HTML: credits removed, Markdown and the TeX of the papers rendered."""
import html
import re

from .formula import formula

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
    r"with|for|at|behind|to|against|after|before|on|and|using|than|between)\s+)(?:the |both )?" + _CITE)
_LEAD = re.compile(r"^\*\*\[?" + _CITE + r"\]?\s*(?:[.:,;]|—|–|-)*\s*")
_ANY = re.compile(_CITE)
_NAMED = re.compile(r"\bthe Stacks [Pp]roject\b|\[?StacksProject\]?|\bStacks [Pp]roject\b")
_SENTENCE = re.compile(r"(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!cf\.)\s+(?=[A-Z\x03*𝒪(])")


def _without_labels(text):
    """Removes the TeX labels, such as (`lem:mates`), which only the source needs."""
    label = r"`(?:lem|def|thm|introthm|prop|cor|rmk|rem|remind|ex|sec|setup|eq|conj|not|que|fact)[a-z]*:[\w-]+`"
    many = label + r"(?:(?:,| and|,\s*and)?\s+" + label + ")*"
    text = re.sub(r"\s*\(" + many + r"\)", "", text)
    text = re.sub(r"\(" + many + r"[,;:]\s*", "(", text)
    return re.sub(r"[,;]\s+" + many + r"(?=[,;)])", "", text)


def without_credits(text, result=lambda tag, part: None):
    """The text without its citations of the Stacks Project and without TeX labels.

    Where a sentence needs the cited result, `result` gives the site's own, as a Markdown link.
    """
    text = _without_labels(re.sub(r"~?\\cite(?:\[[^\]]*\])?\{(?:[Ss]tacks[^}]*|0\w{3})\}", "", text))
    if not re.search(r"[Ss]tacks|\b" + _T, text):
        return text
    code = []

    def stash(m):
        if m[0].startswith(("`@[stacks", "`stacks`")):
            return "@[stacks]"
        if re.search(r"\bstacks 0|^`(?:Tag |Stacks )?" + _T, m[0]) and m[0].count("\n") < 2:
            return " the Stacks Project "
        code.append(m[0])
        return f"\x03{len(code) - 1}\x03"
    text = re.sub(r"^```.*?^\s*```|(`+).+?\1|(?<!\\)\$[^$]+\$", stash, text, flags=re.S | re.M)
    paragraphs = [_clean(p, i == 0, result) for i, p in enumerate(re.split(r"\n\s*\n", text))]
    text = "\n\n".join(p for p in paragraphs if p.strip())
    return re.sub(r"\x03(\d+)\x03", lambda m: _in_code(code[int(m[1])]), text)


def title(text, path):
    """A file's title without credits; its name in words if nothing is left."""
    text = re.sub(r"^(?:A known result|The standard (?:situation|definition|formula))\s*(?:[:,—–-]+\s*|$)", "",
                  without_credits(text)).strip().rstrip(".")
    if not text:
        text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", path.rsplit("/", 1)[-1]).capitalize()
    return text if text[0] in "`$" else text[0].upper() + text[1:]


_GRAMMAR = [(re.compile(a), b) for a, b in (
    (r"\b(?:[Tt]he|[Aa]n?) (?=\[\w+ [\d.]+\]\(/)", ""),
    (r",?\s*the standard result(?=\s*[,;)])", ""),
    (r"\(\s*the standard result\s*[:,;]?\s*", "("),
    (r"\*\*\s+the standard result\s*[:.]", "**"),
    (r"\b(?:[Tt]he|[Aa]n?|[Bb]oth|[Tt]his|[Ii]ts) the standard result\b", "the standard"),
    
    (r"([.!?]\*\*|[.!?]) the standard result", r"\1 The standard result"),
    (r"(?:\b[Tt]he )?\bthis result(?=\s*[,;)])", ""),
    (r"([.!?](?:\*\*)?)\s+this result\s*[:.,—]\s*(\w)", lambda m: m[1] + " " + m[2].upper()),
    (r"([.!?](?:\*\*)?\s+|^\*{0,2})this result", r"\1This result"),
    (r"^(\*\*)?[Tt]his result\s*[:.,—]\s*", r"\1"),
    (r"\b(?:This|[Ii]t) is this result(?: for| at)?\b", "This is the statement"),
    (r"^the standard result", "The standard result"))]


def _clean(p, first, result):
    p = _URL.sub(lambda m: m[1] if m[1] and not re.search(_T, m[1]) and "acks" not in m[1] else m[1] or "", p)
    p = _BARE.sub("", _BRACKETS.sub("", p))
    p = re.sub(r"(?:(?<=[.!?])\s+|^)(?:[^.!?]|\.(?=\S))*(?:@\[stacks|\b[Ss]tacks (?:attribute|tag|label)s?\b(?!\s+`?0))(?:[^.!?]|\.(?=\S))*(?:[.!?](?=\s|$)|$)", "", p)
    p = re.sub(r"\b[Pp]art \((\w+)\)(?= of " + _CITE + ")", r"part (\1)", p)
    q = _LEAD.sub("**", p.lstrip())
    if q != p.lstrip():                     # the label opened a bold phrase: close or drop it
        p = re.sub(r"^\*\*\s*\*\*\s*[.:,]?\s*", "", q)
        p = re.sub(r"^\*\*\s+", "**", p)
        head = re.match(r"\*\*(.+?)\*\*", p, re.S)
        if head and re.fullmatch(r"\W*", head[1]):
            p = p[head.end():].lstrip()
    p = _PHRASE.sub("", p)
    if _ANY.search(p) or _NAMED.search(p):
        parts = _SENTENCE.split(p)
        kept = [s for i, s in enumerate(parts)
                if (first and i == 0) or not (_ANY.search(s) or _NAMED.search(s)) or _states(s)]
        p = " ".join(kept)
        p = _NAMED.sub("the literature", _ANY.sub(lambda m: _noun(m, result), p))
        for pattern, value in _GRAMMAR:
            p = pattern.sub(value, p)
        p = p.replace("the standard result", "a known result").replace("The standard result", "A known result")
    p = re.sub(r"\s*\((?:Lemma|Proposition|Theorem|Section) \d+\.\d+\.\d+\)", "", p)
    p = re.sub(r"AxiomMath/Stacks(['’])?", lambda m: "AxiomMath" + ("'s" if m[1] else ""), p)
    p = re.sub(r"\b[Tt]he terminology is that of Stacks and of\b", "The terminology is that of", p)
    p = re.sub(r"\[?Stacks,?\s*(the standard \w+)\]?", r"\1", p)
    p = re.sub(r"\s?/?\bStacks(?:-Project|['’]s?)?(?=[\s,.;:)])", "", p)
    p = re.sub(r"\*\*\s*[.:,;]*\s*\*\*", "", p)
    p = re.sub(r"^(\*\*)?['’]s ", r"\1The ", p)
    p = re.sub(r"[ \t]+([,.;)])", r"\1", re.sub(r"\(\s*[,;.]?\s*\)|\[\s*[,;.]?\s*\]", "", p))
    p = re.sub(r"([,;:])\s*([.;:])", r"\2", p)
    p = re.sub(r"\b0[0-9][0-9A-Z]{2}(?:, 0[0-9A-Z]{3})*(?:,? (?:and|or) 0[0-9A-Z]{3})", "the standard results", p)
    p = p.strip("\n")
    lead = re.match(r"\s*(\*\*)?([a-z])", p) if first else None
    if lead:
        p = p[:lead.start(2)] + lead[2].upper() + p[lead.end(2):]
    return p


def _in_code(code):
    code = re.sub(r"StacksFrontier[/.]", "", code)
    code = re.sub(r"\(Tag 0\w{3}[^)]*\)|(?:of )?\bTag 0\w{3}\b", lambda m: " " * len(m[0]), code)
    return re.sub(r"\s*(?:(?:of|by) )?(?:\(Stacks 0\w{3}[^)]*\)|\bStacks 0\w{3})", "", code)


def _noun(m, result):
    """What stands for a citation in the middle of a sentence."""
    tag = re.search(r"\b" + _T, m[0])
    part = re.search(r"\((\w{1,4})\)|\b(?:part|clause|item)s? (\w+)", m[0][tag.end():]) if tag else None
    if tag and (found := result(tag[0], (part[1] or part[2]) if part else "")):
        return found
    kind = re.search(r"Situation|Definition|Equation", m[0])
    return "the standard " + (kind[0].lower() if kind else "result")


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


class Renderer:
    """Renders text; `cite` and `declaration` give the links of a source and of a Lean name."""

    def __init__(self, cite, declaration, numbers, link=lambda url: url if url.startswith("http") else None):
        self.cite, self.declaration, self.numbers, self.link = cite, declaration, numbers, link

    def render(self, text, tex=False, key=None):
        keep = []

        def stash(value):
            keep.append(value)
            return f"\x00{len(keep) - 1}\x00"

        text = re.sub(r"^```\w*\n(.*?)^\s*```\s*$", lambda m: "\n\n" + stash(
            "<pre>" + html.escape(m[1].rstrip()) + "</pre>") + "\n\n", text, flags=re.S | re.M)
        text = re.sub(r"(`+)(.+?)\1", lambda m: stash(self._code(m[2])), text, flags=re.S)
        text = re.sub(r"\\begin\{(displaymath|equation|align|gather|multline)(\*?)\}(.*?)\\end\{\1\2\}",
                      lambda m: "\n\n" + stash(self._display(m[3], m[1])) + "\n\n", text, flags=re.S)
        text = re.sub(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]", lambda m: "\n\n" + stash(
            self._display(m[1] or m[2], "")) + "\n\n", text, flags=re.S)
        text = re.sub(r"(?<!\\)\$((?:\\text\w*\{(?:[^{}$]|\$[^$]*\$)*\}|[^$])+?)\$|\\\((.+?)\\\)", lambda m: stash(
            '<span class="m">' + html.escape(_math(m[1] or m[2])) + "</span>"), text, flags=re.S)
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

    def inline(self, text):
        return re.sub(r"^<p>|</p>$", "", self.render(" ".join(text.split())))

    def _code(self, code):
        code = " ".join(code.split())
        link = self.declaration(code)
        if not link and (tex := formula(code)):
            return f'<span class="m">{html.escape(tex)}</span>'
        body = f"<code>{html.escape(code)}</code>"
        return f'<a href="{link}">{body}</a>' if link else body

    def _display(self, body, env):
        body = re.sub(r"\\label(?:\[[^\]]*\])?\{[^}]*\}", "", body).strip()
        if "tikzcd" in body:
            from .diagram import diagram
            return diagram(body)
        if env in ("align", "gather", "multline"):
            inner = "aligned" if env == "align" else "gathered"
            body = f"\\begin{{{inner}}}{body}\\end{{{inner}}}"
        return '<div class="M">' + html.escape(_math(body)) + "</div>"

    def _tex(self, s, key):
        s = re.sub(r"\\label(?:\[[^\]]*\])?\{[^}]*\}", "", s)
        s = re.sub(r"\\begin\{(?:enumerate|itemize)\}(?:\[[^\]]*\])?|\\end\{(?:enumerate|itemize)\}", "\n\n", s)
        s = re.sub(r"\\item\s*(?:\[([^\]]*)\])?\s*", lambda m: "\n* " + (m[1] + " " if m[1] else ""), s)

        def reference(m):
            names = [self.numbers.get((key, l.strip())) for l in m[2].split(",")]
            if m[1] == "eqref":
                return " and ".join(f"({n[1].split()[-1]})" if n else "the condition above" for n in names)
            return " and ".join(f"{n[0]} {n[1]}" if n else "the result cited there" for n in names)
        s = re.sub(r"\\(Cref|cref|eqref|ref|autoref)\{([^}]*)\}", reference, s)
        s = re.sub(r"\\cite(?:\[([^\]]*)\])?\{([^}]*)\}",
                   lambda m: "[" + m[2] + (", " + m[1] if m[1] else "") + "]", s)
        s = re.sub(r"\\footnote\{", "\\\\emph{", s)
        for macro, tag in _TEXT_MACROS.items():
            while (i := s.find("\\" + macro + "{")) >= 0:
                a = i + len(macro) + 1
                b = _group(s, a)
                s = s[:i] + f"\x01{tag}\x01" + s[a + 1:b] + f"\x01/{tag}\x01" + s[b + 1:]
        s = s.replace("~", " ").replace("``", "“").replace("''", "”").replace("\\ ", " ")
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
            bullet = re.match(r"\s*(?:[*+-]|(\d+)[.)]|\((\d+|[ivx]+|[a-h])\))\s+(.*)", line)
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
