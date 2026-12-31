"""Reads the public declarations of a Lean file as text, without Lean."""
import re
from bisect import bisect_right
from dataclasses import dataclass, field

KINDS = ("theorem", "lemma", "def", "abbrev", "structure", "class", "instance", "inductive",
         "opaque", "alias")
MODIFIERS = r"(?:(?:public|private|protected|noncomputable|meta|scoped|local|nonrec|unsafe|partial|irreducible_def)\s+)*"
_COMMENT = re.compile(r'/-|--|"|\'(?:\\.|[^\\\'\n])\'')
_COMMENT_EDGE = re.compile(r"/-|-/")
_STRING_END = re.compile(r'(?:[^"\\]|\\.)*"', re.S)
_NAME = r"(?:«[^»]*»|[^\s:({\[⦃«»,.]+)(?:\.(?:«[^»]*»|[^\s:({\[⦃«».,]+))*"
_SCOPE = re.compile(_NAME)
_DECLARED = re.compile(r"\s*(?:\(priority\s*:=[^)]*\)\s*)?(" + _NAME + ")")
_COMMAND = re.compile(
    r"(?:^|(?<=\] )|(?<= in ))(?P<mod>" + MODIFIERS + r")(?:(?P<kind>theorem|lemma|def|abbrev|structure|class\s+inductive|class|"
    r"instance|inductive|opaque|alias|irreducible_def|namespace|section|end|mutual)\b"
    r"|(?P<attr>attribute\s*\[))[ \t]*", re.M)
_PREFIX = re.compile(r"(?:open|omit|include|set_option|variable)\b.* in$")
_TAG = re.compile(r'\bpaper\s+(\w+)\s+"([^"]*)"((?:\s*"[^"]*")*)')
_STACKS = re.compile(r'\bstacks\s+([0-9A-Z]{4})\b(?:\s*"([^"]*)")?')


@dataclass
class Tag:
    """A result of a source: its key, its label and the part or variant."""
    key: str
    label: str
    note: str = ""


@dataclass
class Decl:
    name: str
    kind: str
    line: int
    doc: str = ""
    papers: list = field(default_factory=list)
    main: bool = False
    anonymous: bool = False
    stacks: list = field(default_factory=list)      # the results of the Stacks Project it states, with the part
    code: str = ""                                  # its Lean text, of main results


@dataclass
class File:
    path: str
    title: str
    summary: str
    imports: list
    decls: list


def mask(text):
    """The text with comments and strings blanked, and the positions of the docstrings."""
    out, docs, pos = [], [], 0
    while m := _COMMENT.search(text, pos):
        start = m.start()
        if m[0] == "--":
            end = text.find("\n", start)
            end = len(text) if end < 0 else end
        elif m[0] == "/-":
            depth, end = 1, start + 2
            while depth:
                e = _COMMENT_EDGE.search(text, end)
                if not e:
                    end = len(text)
                    break
                depth += 1 if e[0] == "/-" else -1
                end = e.end()
            if text.startswith("/--", start):
                docs.append((start, end))
        elif m[0] == '"':
            e = _STRING_END.match(text, start + 1)
            end = e.end() if e else len(text)
        else:
            end = m.end()
        out.append(text[pos:start])
        out.append(re.sub(r"[^\n]", " ", text[start:end]))
        pos = end
    out.append(text[pos:])
    return "".join(out), docs


def _attributes_before(masked, pos):
    """The start of the attribute blocks `@[…]` that end just before `pos`."""
    start = pos
    while True:
        i = start - 1
        while i >= 0 and masked[i].isspace():
            i -= 1
        if i < 0 or masked[i] != "]":
            return start
        depth, j = 0, i
        while j >= 0:
            depth += (masked[j] == "]") - (masked[j] == "[")
            if depth == 0:
                break
            j -= 1
        if j < 1 or masked[j - 1] != "@":
            return start
        start = j - 1


def _tags(attributes):
    papers = []
    for m in _TAG.finditer(attributes):
        notes = re.findall(r'"([^"]*)"', m[3])
        papers.append(Tag(m[1], m[2], " ".join(" ".join(notes).split())))
    return papers, bool(papers) or bool(re.search(r"\bstacks\s+[0-9A-Z]{4}\b", attributes))


def _closing(masked, start):
    depth = 1
    for i in range(start, len(masked)):
        depth += (masked[i] == "[") - (masked[i] == "]")
        if not depth:
            return i
    return len(masked)


_NEXT = re.compile(r"\n(?=[^\s|})\]⟩])(?!(?:where|by|termination_by|decreasing_by|deriving)\b)")
_CREDIT = re.compile(r"[Ss]tacks|\b0[0-9A-Z]{3}\b")


def _code(text, masked, start):
    """The declaration at `start`, without its comments that cite the Stacks Project."""
    m = _NEXT.search(masked, start)
    end = start + len(masked[start:m.start() if m else len(text)].rstrip())
    out, pos = [], start
    for c in re.finditer(r"--[^\n]*(?:\n[ \t]*--[^\n]*)*|/-.*?-/", text[start:end], re.S):
        a, b = start + c.start(), start + c.end()
        if a < pos or masked[a:b].strip() or not _CREDIT.search(c[0]):
            continue
        line = text.rfind("\n", 0, a)
        if not text[line + 1:a].strip():          # the comment has its lines for itself
            a = max(line, pos)
        out.append(text[pos:a].rstrip(" "))
        pos = b
    return ("".join(out) + text[pos:end]).rstrip()


def parse(path, text):
    """The file at `path` (relative to `library/`, without `.lean`)."""
    masked, docs = mask(text)
    head = re.search(r"/-!\s*#\s+(.+?)(?=\n\s*\n|\n#|\n\*|-/)(.*?)(?=\n## (?:References|Tags)\b|-/)", text, re.S)
    title, summary = (" ".join(head[1].split()), head[2].strip()) if head else ("", "")
    imports = re.findall(r"^(?:public )?(?:meta )?import (?:all )?([\w.«»]+)", masked, re.M)
    module = re.search(r"^module\s*$", masked, re.M)
    line_starts = [0] + [m.end() for m in re.finditer("\n", text)]
    scopes, decls, later = [], [], []

    for m in _COMMAND.finditer(masked):
        start = _attributes_before(masked, m.start())
        before = masked[masked.rfind("\n", 0, start) + 1:start].strip()
        if before and not _PREFIX.match(before):
            continue
        modifiers = m["mod"].split()
        if m["attr"]:
            end = _closing(masked, m.end())
            names = masked[end + 1:masked.find("\n", end + 1)].split()
            papers, main = _tags(text[m.end():end])
            stacks = _STACKS.findall(text[m.end():end])
            later += [(n, papers, stacks) for n in names] if main else []
            continue
        kind = m["kind"]
        public = "public" in modifiers or (not module) or any(s[2] for s in scopes)
        if kind in ("namespace", "section", "mutual"):
            n = _SCOPE.match(masked, m.end())
            name = n[0] if n else ""
            # `namespace A.B` opens two scopes, which `end A.B` or `end B`, `end A` closes.
            opened = re.findall(r"«[^»]*»|[^.«»]+", name) or [""]
            scopes += [(kind, part, "public" in modifiers and not i) for i, part in enumerate(opened)]
            continue
        if kind == "end":
            n = _SCOPE.match(masked, m.end())
            count = len(re.findall(r"«[^»]*»|[^.«»]+", n[0])) if n and scopes and scopes[-1][1] else 1
            del scopes[max(0, len(scopes) - count):]
            continue
        if "private" in modifiers or "local" in modifiers or not public:
            continue
        kind = "def" if kind == "irreducible_def" else kind.split()[0]
        n = _DECLARED.match(masked, m.end())
        space = ".".join(s[1] for s in scopes if s[0] == "namespace" and s[1])
        line = bisect_right(line_starts, m.start())
        anonymous = not n or n[1] in (":=", "=")
        if anonymous:
            if kind != "instance":
                continue
            name = f"{space}.instance_{line}" if space else f"instance_{line}"
        else:
            name = n[1]
            if name.startswith("_root_."):
                name = name[7:]
            elif space:
                name = f"{space}.{name}"
        doc = ""
        for a, b in reversed(docs):
            if b <= start:
                if not masked[b:start].strip():
                    doc = text[a + 3:b - 2].strip()
                break
        papers, main = _tags(text[start:m.start()])
        decls.append(Decl(name, kind, line, doc, papers, main, anonymous, _STACKS.findall(text[start:m.start()]),
                          _code(text, masked, m.start())))
    for name, papers, stacks in later:
        for d in decls:
            if d.name == name or d.name.endswith("." + name):
                d.main, d.papers, d.stacks = True, d.papers + papers, d.stacks + stacks
    for d in decls:
        if not d.main:
            d.code = ""
    return File(path, title, summary, imports, decls)
