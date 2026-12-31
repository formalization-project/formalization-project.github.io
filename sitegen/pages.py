"""The pages of the site."""
import html
import json
import re
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
from urllib.parse import quote

from . import text

NAME = "Formalization Project"
REPOSITORY = "https://github.com/lankp/Formalization-Project"
MENU = [("/attribution/", "Attribution"), ("/browse/", "Table of contents"),
        ("/bibliography/", "Bibliography"), ("/search/", "Search")]
MATHLIB = "https://leanprover-community.github.io/mathlib4_docs/find/?pattern="
KINDS = {"theorem": "Theorem", "lemma": "Lemma", "alias": "Theorem", "instance": "Instance"}
STATUS = {"P": "proved", "D": "definition", "N": "no statement", "—": "open", "Q": "open question"}
KIND_WORDS = (r"(?:Theorem|Lemma|Proposition|Corollary|Definition|Remark|Example|Setup|Notation|Reminder|Lemma-Definition|"
              r"Question|Conjecture|Equation|Construction)s?")
_LABEL = re.compile(r"^\*\*" + KIND_WORDS + r" [\w.]+(?: \([^)]*\))*\*\*\s*(?:\(`[^`]*`(?:[^()]|\([^()]*\))*\))?[.,:;]?\s*")
_QUOTE = re.compile(r"Source statement:?\s*")

esc = html.escape
site = None          # the Site of a worker process


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


class Site:
    def __init__(self, library, commit, out, results, sentences={}, proofs={}):
        self.proofs = proofs
        self.library, self.commit, self.out = library, commit, Path(out)
        self.names, self.short = {}, defaultdict(list)
        self.tagged = defaultdict(list)
        for f in self.files:
            for d in f.decls:
                self.names.setdefault(d.name, d)
                if not d.anonymous:
                    self.short[d.name.rsplit(".", 1)[-1]].append(d)
                for t in d.papers:
                    self.tagged[t.key, t.label].append((d, t))
        self.stated = defaultdict(list)
        for f in self.files:
            for d in f.decls:
                for tag, part in d.stacks:
                    self.stated[tag].append((part, d))
        self.table, self.sentences, self.missing_results = results, sentences, defaultdict(set)
        self.opening = {}                  # the declaration whose description opens with a tag, if it is the only one
        for f in self.files:
            for d in f.decls:
                if m := re.match(r"\*{0,2}\[?(?:Stacks(?: Project)?,? )?(?:Tag )?(0[0-9A-Z]{3})\]?(?:[.:]|\*\*)", d.doc):
                    self.opening[m[1]] = None if m[1] in self.opening else d
        self.renderer = text.Renderer(self.cite, self.find, library.numbers,
                                      lambda url: url if url.startswith(("http", "/")) else None, self.place, library.cited)
        self.documents = text.Renderer(self.cite, lambda code: None, library.numbers, self.document_link, cited=library.cited)

    @property
    def files(self):
        return [f for c in self.library.chapters for s in c.sections for f in s.files]

    # ------------------------------------------------------------ links
    def clean_proof(self, tex, d):
        """A printed proof, cleaned as the descriptions are; no sentence is left out."""
        def result(tag, part):
            found = self.own_result(tag, part, d)
            if not found:
                self.missing_results[tag].add(d.name)
            return found or "the cited result"
        return text.printed(text.without_credits(tex, result))

    def clean(self, value, own=None):
        """`value` with the library's own results in place of those of the Stacks Project."""
        def result(tag, part):
            return self.own_result(tag, part, own)
        value = text.without_credits(value, result, lambda tag: own and self.missing_results[tag].add(own.name))
        value = text.without_numbers(value, result)
        return text.without_own(value) if own else value

    def report(self):
        """The citations for which the site names no result, and the sentences of main results that it leaves out,
        as Markdown; empty if there are none."""
        self.unclear = {}
        for f in self.files:
            for d in f.decls:
                if d.main and self.names[d.name] is d:
                    said, _, unclear = self.said(d)
                    for sentence in unclear:
                        self.unclear.setdefault(text.key(sentence), (d.name, " ".join(sentence.split())))
                    if not said and not unclear:
                        self.unclear.setdefault(self.own_key(d), (d.name, "no statement in the description"))
                else:
                    self.clean(d.doc, d)
                for t in d.papers:
                    self.clean_proof(self.printed(t) or "", d)
        lines = [f"- `{tag}`: cited by {', '.join(f'`{n}`' for n in sorted(names)[:3])}"
                 for tag, names in sorted(self.missing_results.items())]
        lines += [f"- `{tag}`: `results.tsv` names `{target}`, which is not in the library"
                  for tag, (kind, target, _) in self.table.items() if kind == "lib" and target not in self.names]
        if lines:
            lines.insert(0, "These tags are cited in descriptions, but neither a declaration of the library nor `results.tsv` "
                         "states them.  The site leaves out the sentences that need them.  Tag the declaration in the library, "
                         "or add a row to `results.tsv`.\n")
        if self.unclear:
            lines += ["\nThese sentences name Lean code, and the site leaves them out.  Write them in plain mathematics in the "
                      "library, or add a row to `sentences.tsv`.\n"]
            lines += [f"- `{k}` `{name}`: {sentence}" for k, (name, sentence) in self.unclear.items()]
        lapsed = [f"- `{name}`: {why}" for name in sorted(self.proofs) if (why := self.lapsed(name))]
        if lapsed:
            lines += ["\nThese proofs in `proofs/` no longer belong to the library, and the site leaves them out.  Read them against "
                      "the new statement, then correct them and their key.\n"] + lapsed
        return "\n".join(lines) + "\n" if lines else ""

    def own_result(self, tag, part, own=None):
        """The library's result for a tag, as Markdown: a main result; else what `results.tsv` names, a declaration
        of the library or of Mathlib or, for what is only a set-up, words; else the one declaration that opens with it."""
        found = [x for x in self.stated.get(tag, ()) if x[1].number]
        if found:
            if any(d is own for _, d in found):
                return "this result"
            _, d = min(found, key=lambda x: (bool(part) and f"({part})" not in x[0], bool(x[0])))
            return f"[{self.kind(d)} {d.number}]({self.permalink(d)})"
        kind, target, phrase = self.table.get(tag, ("", "", ""))
        if kind == "tag":
            return self.own_result(target, part, own)
        if kind == "lib" and target in self.names:
            d = self.names[target]
            if d is own:
                return "this result"
            return f"[{f'{self.kind(d)} {d.number}' if d.number else phrase}]({self.permalink(d)})"
        if kind == "mathlib":
            return f"[{phrase}]({MATHLIB}{quote(target)}#doc)"
        if kind == "none":
            return phrase
        d = self.opening.get(tag)
        return f"[a supporting {'result' if d.kind in KINDS else 'definition'}]({self.permalink(d)})" if d and d is not own else (
            "this result" if d else None)

    def cite(self, key):
        if key not in self.library.sources:
            return None
        return f"/bibliography/{key}/" if self.has_page(key) else f"/bibliography/#{key}"

    def has_page(self, key):
        return key in self.library.coverage or any(k == key for k, _ in self.tagged)

    def find(self, code):
        """The page of the file or declaration that `code` names, if it is the only one."""
        if m := re.fullmatch(r"(?:library/)?(\w+/[\w/]+)\.lean", code):
            return f"/{m[1]}/" if m[1] in self.library.by_path and hasattr(self.library.by_path[m[1]], "section") else None
        if not re.fullmatch(r"[^\s(){}\[\]:]{6,}", code):
            return None
        d = self.named(code)
        return self.permalink(d) if d else None

    def named(self, code):
        """The declaration that `code` names, if it is the only one."""
        d = self.names.get(code)
        if not d:
            found = [x for x in self.short.get(code.rsplit(".", 1)[-1], ())
                     if x.name == code or x.name.endswith("." + code)]
            d = found[0] if len(found) == 1 else None
        return d

    def document_link(self, url):
        """A link of a Markdown file of the library's repository."""
        if url.startswith(("http", "#")):
            return url if url.startswith("http") else None
        path = re.sub(r"^(?:\.\./)+", "", url)
        pages = {"results/COVERAGE.md": "/bibliography/", "FORMALIZATION.md": "/browse/"}
        return pages.get(path) or f"{REPOSITORY}/blob/{self.commit}/{path}"

    def permalink(self, d):
        """The page of a main result; of another declaration the place in its file."""
        if d.main and self.names[d.name] is d:
            return f"/result/{quote(d.name)}/"
        return f"/{d.file.path}/#{quote(d.name)}"

    def lean(self, f, line=None):
        return f"{REPOSITORY}/blob/{self.commit}/library/{f.path}.lean" + (f"#L{line}" if line else "")

    # ------------------------------------------------------------ frame
    def write(self, url, title, body, crumbs=(), side="", source="", scripts=""):
        crumb = " › ".join(f'<a href="{u}">{t}</a>' if u else f"<span>{t}</span>" for u, t in crumbs)
        plain = html.unescape(re.sub(r"<[^>]+>", "", title))
        issue = (f"{REPOSITORY}/issues/new?title=" + quote(f"Site: {plain}"[:150]) + "&body=" + quote(
            f"Page: https://formalization-project.github.io{url}\n" + (f"Source: {source}\n" if source else "")
            + f"Commit: {self.commit}\n\nThe suggested change:\n\n"))
        menu = "".join(f'<a href="{u}"{" aria-current=page" if u == url else ""}>{t}</a>' for u, t in MENU)
        name = NAME if url == "/" else f"{plain} — {NAME}"
        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(name)}</title>
<link rel="stylesheet" href="/static/katex/katex.min.css">
<link rel="stylesheet" href="/static/style.css">
<script defer src="/static/katex/katex.min.js"></script>
<script defer src="/static/site.js"></script>{scripts}
</head>
<body>
<header><a class="name" href="/">{NAME}</a><nav aria-label="Site">{menu}</nav></header>
<div class="page{' with-side' if side else ''}">
{side}<main>
{f'<p class="crumbs">{crumb}</p>' if crumb else ''}
{body}
<footer><a href="{esc(issue)}">Suggest a change</a></footer>
</main>
</div>
</body>
</html>
"""
        target = self.out / url.strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")

    def crumbs(self, chapter, section=None):
        part = next(p for p in self.library.parts if chapter in p.chapters)
        out = [("/browse/", "Contents"), (f"/browse/#part-{part.number}", esc(part.title))]
        if section:
            out.append((chapter.url, f"{chapter.number}. {esc(chapter.title)}"))
        return out

    def neighbours(self, items, item, label):
        i = items.index(item)
        before, after = items[i - 1] if i else None, items[i + 1] if i + 1 < len(items) else None
        left = f'<a rel="prev" href="{before.url}">‹ {label(before)}</a>' if before else "<span></span>"
        right = f'<a rel="next" href="{after.url}">{label(after)} ›</a>' if after else "<span></span>"
        return f'<nav class="turn" aria-label="Previous and next">{left}{right}</nav>'

    # ------------------------------------------------------------ declarations
    @staticmethod
    def note(tag):
        note = text.without_credits(tag.note or "")
        return text.typeset(note) if len(note) < 60 and text.is_plain(note) and not re.search(r"[a-z][A-Z]", note) else ""

    def reference(self, d):
        """The results of the papers that a declaration carries."""
        out = []
        for t in d.papers:
            kind = self.library.numbers.get((t.key, t.label))
            name = f"{kind[0]} {kind[1]}" if kind else (t.label if re.match(r"[\d.]+", t.label) else "")
            note = self.note(t)
            if note.startswith("(") and note in name:
                note = ""
            label = ", ".join(x for x in (t.key, name) if x) + (f" {note}" if note.startswith("(") else
                                                                f", {note}" if note else "")
            link = self.cite(t.key)
            out.append(f'<a href="{link}">[{self.renderer.inline(label)}]</a>' if link else f"[{esc(label)}]")
        return " ".join(out)

    def kind(self, d):
        for t in d.papers:
            found = self.library.numbers.get((t.key, t.label))
            if found and (not t.note or t.note.startswith("(")):
                return found[0]
        return KINDS.get(d.kind, "Definition")

    def split(self, d):
        """The statement that a docstring quotes from a paper, and the rest of the docstring."""
        doc = _LABEL.sub("", self.clean(d.doc, d)) if d.papers else self.clean(d.doc, d)
        for t in d.papers:                  # its own number in the paper stands beside the result
            doc = doc.replace(f" ({' '.join(self.library.numbers.get((t.key, t.label), '?'))})", "")
        m = _QUOTE.search(doc)
        if not m or not d.papers:
            return "", doc
        start = m.end()
        if doc[start:start + 1] == '"':
            close = re.compile(r'"(?=[\s.,:;)]|$)').search(doc, start + 1)
            end = close.end() if close else len(doc)
            quoted = doc[start + 1:close.start() if close else end]
        else:
            stop = re.compile(r"\n\s*\n").search(doc, start)
            end = stop.start() if stop else len(doc)
            quoted = doc[start:end]
        rest = (doc[:m.start()].rstrip() + "\n\n" + doc[end:].lstrip(" .")).strip()
        exact = any(not t.note or t.note.startswith("(") for t in d.papers)
        quoted = re.sub(r"\s*\(`(?:\w+):[^`\s]*`\)", "", re.sub(r"`([a-z]{3,})'(?!`)", "‘\\1’", quoted))
        return (quoted, rest) if exact else ("", rest)

    def place(self, key, label):
        """The page of the declaration that states the result with this label."""
        found = self.tagged.get((key, label))
        return self.permalink(min(found, key=lambda x: bool(x[1].note))[0]) if found else None

    def said(self, d):
        """The statement of a declaration, whether it is TeX quoted from a paper, and what is only in the Lean source."""
        quoted, rest = self.split(d)
        if quoted and text.is_plain(quoted):
            return quoted, True, []
        if d.main and (own := self.sentences.get(self.own_key(d))):
            return own, False, []
        said, unclear = text.statement(self.numbered(rest, d), self.sentences)
        return said, False, unclear

    @staticmethod
    def own_key(d):
        """The key in `sentences.tsv` of the whole statement of a main result, for a description that gives none: it changes with
        the description and with the statement in Lean."""
        return text.key(d.doc + "\n" + re.split(r"\s:=|\swhere\b", d.code)[0])

    def numbered(self, value, own):
        """`value` with the numbers of main results in place of their Lean names."""
        def number(m):
            d = self.named(m[1])
            if not d or d is own or not d.number:
                return m[0]
            return f"[{self.kind(d)} {d.number}]({self.permalink(d)})"
        return re.sub(r"(?<![`\[])`([^`\s]{6,})`(?![`\]])", number, value)

    def statement(self, d):
        said, tex, unclear = self.said(d)
        shown = self.renderer.render(said, tex=tex, key=d.papers[0].key if tex else None) if said else ""
        if unclear if said else d.main:
            what = "Part of this statement is given only" if said else "The statement is given"
            shown += f'<p class="note">{what} in the <a href="{self.lean(d.file, d.line)}">Lean source</a>.</p>'
        return f'<div class="statement">{shown}</div>' if shown else ""

    def source(self, d):
        return f'<p class="lean"><a href="{self.lean(d.file, d.line)}">Lean source</a>'

    def result(self, d):
        """A result in the list of its section."""
        reference = self.reference(d)
        return (f'<article id="{esc(d.name)}"><h3><a href="{self.permalink(d)}">'
                f"{self.kind(d)} {d.number}</a>{f' <span class=ref>{reference}</span>' if reference else ''}</h3>"
                f'{self.statement(d)}{self.source(d)}'
                + (f' <a href="{self.permalink(d)}">Proof</a>' if self.proof(d) else "") + "</p></article>")

    @staticmethod
    def proof_key(d):
        """The key of the statement of a result in Lean: a proof in `proofs/` lapses when it changes."""
        return text.key(re.split(r"\s:=", d.code)[0])

    _RESULT = re.compile(r"\[\[(?:([^\]|]+)\|)?([^\]|]+)\]\]")

    def lapsed(self, name):
        """Why a proof in `proofs/` cannot be shown; empty if it can."""
        key, body = self.proofs[name]
        d = self.names.get(name)
        if not d:
            return "the library has no such result"
        if key != self.proof_key(d):
            return f"the statement has changed; its key is `{self.proof_key(d)}`"
        lost = [m[2] for m in self._RESULT.finditer(body)
                if not (x := self.named(m[2])) or not (x.number or m[1])]
        return f"it cites {', '.join(f'`{n}`' for n in lost)}, which is not a numbered result" if lost else ""

    def proof(self, d):
        """The proof of a result: the printed one of its paper, else the one in `proofs/`; empty if there is none."""
        printed = list(dict.fromkeys((t.key, x) for t in d.papers if (x := self.printed(t))))
        if printed:
            return "".join(self.renderer.render(self.clean_proof(x, d), tex=True, key=k) for k, x in printed)
        if d.name not in self.proofs or self.lapsed(d.name):
            return ""
        def cite(m):
            x = self.named(m[2])
            return f"[{m[1] or f'{self.kind(x)} {x.number}'}]({self.permalink(x)})"
        return self.renderer.render(self._RESULT.sub(cite, self.proofs[d.name][1]))

    def printed(self, t):
        return self.library.proofs.get((t.key, self.library.numbers.get((t.key, t.label), ("", ""))[1].split(" ")[0]))

    def result_page(self, d):
        """The page of a main result: the result, its Lean source and, if it has one, its proof."""
        if self.names[d.name] is not d:
            return
        section, name, reference = d.file.section, f"{self.kind(d)} {d.number}", self.reference(d)
        proof = self.proof(d)
        i = section.results.index(d)
        links = [f'<a rel="{r}" href="{self.permalink(x)}">{a}{self.kind(x)} {x.number}{b}</a>' if x else "<span></span>"
                 for r, x, a, b in (("prev", section.results[i - 1] if i else None, "‹ ", ""),
                                    ("next", (section.results[i + 1:] or [None])[0], "", " ›"))]
        self.write(f"/result/{d.name}/", name,
                   f"<h1>{name}{f' <span class=ref>{reference}</span>' if reference else ''}</h1>{self.statement(d)}"
                   f'{self.source(d)}</p>'
                   + (f'<h2>Proof</h2><div class="proof">{proof}</div>' if proof else "") +
                   f'<nav class="turn" aria-label="Previous and next">{"".join(links)}</nav>',
                   self.crumbs(d.file.chapter, section) + [(section.url, f"{section.number} {esc(section.title)}")],
                   source=self.lean(d.file, d.line))

    def declaration(self, d):
        name = "instance" if d.anonymous else esc(d.name)
        number = f' <a class="ref" href="{self.permalink(d)}">{self.kind(d)} {d.number}</a>' if d.main else ""
        return (f'<article class="small" id="{esc(d.name)}"><p class="lean"><span class="kind">{d.kind}</span> '
                f'<a href="{self.lean(d.file, d.line)}">{name}</a>{number}</p>'
                f"{self.statement(d) if d.doc else ''}</article>")

    def heading(self, d):
        """What a list shows of a result: its first bold phrase, else its first sentence."""
        said, tex, _ = self.said(d)
        if tex:
            rest = text.statement(self.numbered(self.split(d)[1], d), self.sentences)[0]
            if m := re.match(r"\*\*(.{8,160}?)[.:]?\*\*", rest, re.S):
                said, tex = m[0], False
        if m := re.match(r"\*\*(.{8,160}?)[.:]?\*\*", said, re.S):
            return self.renderer.inline(m[1])
        return self.renderer.inline(text.opening(said), tex=tex, key=d.papers[0].key if tex else None)

    # ------------------------------------------------------------ pages of the library
    def side(self, chapter, current):
        items = "".join(f'<li><a href="{s.url}"{" aria-current=page" if s is current else ""}>'
                        f"<span>{s.number}</span> {esc(s.title)}</a></li>" for s in chapter.sections)
        return (f'<aside><p><a href="{chapter.url}">{chapter.number}. {esc(chapter.title)}</a></p>'
                f"<ol>{items}</ol></aside>\n")

    def chapter_page(self, chapter):
        rows = []
        for s in chapter.sections:
            results = "".join(f'<li><a href="{self.permalink(d)}">{self.kind(d)} {d.number}</a> '
                              f"{self.heading(d)}</li>" for d in s.results)
            count = plural(len(s.results), "main result") if s.results else plural(len(s.files), "file")
            inner = f"<details><summary>{count}</summary><ul>{results}</ul></details>" if results else (
                f'<p class="note">{count}</p>')
            rows.append(f'<li><a class="t" href="{s.url}"><span>{s.number}</span> {esc(s.title)}</a>{inner}</li>')
        turn = self.neighbours(self.library.chapters, chapter, lambda c: f"{c.number}. {esc(c.title)}")
        self.write(chapter.url, f"Chapter {chapter.number}: {esc(chapter.title)}",
                   f"<h1><span>Chapter {chapter.number}</span> {esc(chapter.title)}</h1>"
                   f'<ol class="sections">{"".join(rows)}</ol>{turn}', self.crumbs(chapter),
                   source=f"{REPOSITORY}/tree/{self.commit}/library/{chapter.folder}")

    def section_page(self, section):
        chapter = section.files[0].chapter
        results = "".join(self.result(d) for d in section.results)
        files = "".join(f'<li><a href="/{f.path}/">{self.renderer.inline(f.title)}</a> '
                        f'<span class="note">{len(f.decls)}</span></li>' for f in section.files)
        total = sum(len(f.decls) for f in section.files)
        listing = (f'<details class="files"{"" if results else " open"}><summary>All {plural(total, "declaration")}, '
                   f'in {plural(len(section.files), "file")}</summary><ul>{files}</ul></details>')
        everything = [s for c in self.library.chapters for s in c.sections]
        turn = self.neighbours(everything, section, lambda s: f"{s.number} {esc(s.title)}")
        self.write(section.url, f"{section.number} {esc(section.title)}",
                   f"<h1><span>{section.number}</span> {esc(section.title)}</h1>{results}{listing}{turn}",
                   self.crumbs(chapter, section), self.side(chapter, section),
                   f"{REPOSITORY}/tree/{self.commit}/library/{chapter.folder}")

    def file_page(self, f):
        title = self.renderer.inline(f.title)
        body = "".join(self.declaration(d) for d in f.decls) or (
            '<p class="note">This file has no public declaration.</p>')
        self.write(f"/{f.path}/", title,
                   f'<h1>{title}</h1><p class="lean"><a href="{self.lean(f)}">Lean source</a></p>{body}',
                   self.crumbs(f.chapter, f.section) + [(f.section.url, f"{f.section.number} {esc(f.section.title)}")],
                   source=self.lean(f))

    # ------------------------------------------------------------ the other pages
    def browse(self):
        out = []
        for p in self.library.parts:
            rows, group = [], ""
            for c in p.chapters:
                if c.group != group:
                    group = c.group
                    rows.append(f'<li class="group">{esc(group)}</li>')
                sections = "".join(f'<li><a href="{s.url}"><span>{s.number}</span> {esc(s.title)}</a></li>'
                                   for s in c.sections)
                rows.append(f'<li><details><summary><span>{c.number}</span> <a href="{c.url}">{esc(c.title)}</a>'
                            f"</summary><ol>{sections}</ol></details></li>")
            out.append(f'<section id="part-{p.number}"><h2>Part {p.number}: {esc(p.title)}</h2>'
                       f'<ol class="chapters">{"".join(rows)}</ol></section>')
        self.write("/browse/", "Table of contents", "<h1>Table of contents</h1>"
                   '<p class="tools"><button type="button" id="all" hidden>Show all sections</button></p>'
                   + "".join(out))

    def index(self):
        lib = self.library
        parts = "".join(
            f'<li><a href="/browse/#part-{p.number}">Part {p.number}: {esc(p.title)}</a> '
            f'<span class="note">chapters {p.chapters[0].number}–{p.chapters[-1].number}</span></li>'
            for p in lib.parts)
        readme = self.readme("")
        self.write("/", NAME, f"<h1>{NAME}</h1>{self.documents.render(readme)}"
                   '<form action="/search/" role="search"><input type="search" name="q" '
                   'placeholder="Search results, Lean names, chapters" aria-label="Search">'
                   "<button>Search</button></form>"
                   f'<h2>Contents</h2><ul class="parts">{parts}</ul>'
                   f'<p class="note">Built from <a href="{REPOSITORY}/tree/{self.commit}">commit {self.commit[:9]}</a> '
                   f'of the <a href="{REPOSITORY}">library</a>.</p>')

    def readme(self, heading):
        """A section of the library's `README.md`; with no heading its introduction."""
        full = (self.library.source / "README.md").read_text(encoding="utf-8")
        if not heading:
            return re.search(r"^# [^\n]*\n(.*?)(?=^## )", full, re.S | re.M)[1].strip()
        m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", full, re.S | re.M)
        return m[1].strip() if m else ""

    def attribution(self):
        """The works the library credits in its `README.md`, each with its address and licence only."""
        works = [m[0] for m in re.finditer(r"^- \*\*.+?\*\* \(<[^>]+>[^)]*\)", self.readme("Attribution"), re.S | re.M)]
        works.append("- **KaTeX** (<https://katex.org>, MIT)")
        self.write("/attribution/", "Attribution", "<h1>Attribution</h1>" + self.documents.render("\n".join(works)),
                   source=f"{REPOSITORY}/blob/{self.commit}/README.md")

    def entry(self, key):
        e = self.library.sources[key]
        links = [f'<a href="https://arxiv.org/abs/{e["arxiv"]}">arXiv:{esc(e["arxiv"])}</a>'] if e.get("arxiv") else []
        if e.get("doi"):
            links.append(f'<a href="https://doi.org/{esc(e["doi"])}">doi</a>')
        where = e.get("version", "")
        where = "" if where.startswith(("arXiv", "the author")) else esc(where).rstrip(".") + ". "
        title = f"<em>{esc(e['title'])}</em>"
        if self.has_page(key):
            title = f'<a href="/bibliography/{key}/">{title}</a>'
        return f"{esc(', '.join(e['authors']))}, {title}. {where}{', '.join(links)}"

    def bibliography(self):
        sources = self.library.sources
        listing = "".join(f'<dt id="{k}">[{k}]</dt><dd>{self.entry(k)}</dd>'
                          for k in sorted(sources, key=lambda k: (sources[k]["authors"][0].split()[-1], k)))
        self.write("/bibliography/", "Bibliography", f'<h1>Bibliography</h1><dl class="bib">{listing}</dl>',
                   source=f"{REPOSITORY}/blob/{self.commit}/sources.toml")
        for key in sources:
            if self.has_page(key):
                self.source_page(key)

    def source_page(self, key):
        def links(found):
            seen, out = set(), []
            for d, t in sorted(found, key=lambda x: bool(x[1].note)):
                if d.name not in seen:
                    seen.add(d.name)
                    note = f" {self.renderer.inline(self.note(t))}" if self.note(t) else ""
                    out.append(f'<a href="{self.permalink(d)}">{d.number}</a>{note}')
            return ", ".join(out)
        rows = []
        if key in self.library.coverage:
            for name, label, status in self.library.coverage[key]:
                if name == "heading":
                    rows.append(f'<tr><th colspan="3">{self.documents.inline(label)}</th></tr>')
                    continue
                kind = self.library.numbers.get((key, label))
                found = list(self.tagged.get((key, label), []))
                if kind:                                # the labels of its items count for a result
                    found += [x for (k, l), v in self.tagged.items() if k == key and l != label
                              and (self.library.numbers.get((k, l)) or ("", ""))[1].startswith(kind[1] + " ") for x in v]
                shown = f"{kind[0]} {kind[1]}" if kind else esc(name)
                rows.append(f"<tr><td>{shown}</td><td>{links(found)}</td><td>{STATUS.get(status, esc(status))}</td></tr>")
        else:
            for (k, label), found in self.tagged.items():
                if k == key:
                    rows.append(f"<tr><td>{esc(label)}</td><td>{links(found)}</td><td>proved</td></tr>")
        self.write(f"/bibliography/{key}/", f"[{key}] {esc(self.library.sources[key]['title'])}",
                   f"<h1><span>[{key}]</span> {esc(self.library.sources[key]['title'])}</h1><p>{self.entry(key)}</p>"
                   f'<table class="results"><tr><th>Result</th><th>On this site</th><th>State</th></tr>{"".join(rows)}'
                   "</table>", [("/bibliography/", "Bibliography")],
                   source=f"{REPOSITORY}/blob/{self.commit}/results/COVERAGE.md")

    def excerpt(self, d):
        """The first sentences of a result, without links, for the list that a search shows."""
        said, tex, _ = self.said(d)
        rest = re.sub(r"\s*(?:\\begin\{|\\\[|\$\$).*", " …", re.split(r"\n\s*\n", said.strip())[0], flags=re.S)
        rest = " ".join(rest.split())
        first, last = "", "Let"
        while (len(first) < 120 or len(first) < 500 and re.match(r"\W*(?:Let|Assume|Suppose|Consider|Denote|Pick|Fix)\b", last)) and (
                more := rest[len(first):].strip()):
            last = text.opening(more)
            first = f"{first} {last}".strip()
        found = self.renderer.inline(first, tex=tex, key=d.papers[0].key if tex else None)
        return re.sub(r"</?a\b[^>]*>", "", found)

    def search(self):
        def plain(value, size):
            value = re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", value)
            value = " ".join(re.sub(r"\*\*|`|(?<![\w*])\*(?=\w)|(?<=\w)\*(?![\w*])", "", value).split())
            return value if len(value) <= size else value[:size].rsplit(" ", 1)[0] + " …"
        entries = [["Chapter", f"{c.number} {c.title}", c.url, "", ""] for c in self.library.chapters]
        for c in self.library.chapters:
            for s in c.sections:
                entries.append(["Section", f"{s.number} {s.title}", s.url, c.title, ""])
                for d in s.results:
                    tags = " ".join(f"{t.key} {' '.join(self.library.numbers.get((t.key, t.label), ()))} {t.label}"
                                    for t in d.papers)
                    entries.append([f"{self.kind(d)} {d.number}", d.name, self.permalink(d), tags,
                                    plain(self.said(d)[0], 220), self.excerpt(d)])
        for k, e in self.library.sources.items():
            entries.append(["Bibliography", f"[{k}] {e['title']}", self.cite(k), ", ".join(e["authors"]), ""])
        names = [[f.path, plain(f.title, 160), [d.name for d in f.decls if not d.main and not d.anonymous]]
                 for f in self.files]
        for name, data in (("results", entries), ("names", names)):
            (self.out / "static" / f"{name}.json").write_text(
                json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        self.write("/search/", "Search", '<h1>Search</h1><form action="/search/" role="search"><input type="search" '
                   'name="q" id="q" aria-label="Search" autofocus><button>Search</button></form>'
                   '<p class="note" id="state" role="status"></p><ol id="found"></ol>'
                   "<noscript><p>The search needs JavaScript.</p></noscript>",
                   scripts='\n<script defer src="/static/search.js"></script>')

    def missing(self):
        page = '<h1>Page not found</h1><p>The page may have moved with a change of the library.  Try the ' \
               '<a href="/search/">search</a> or the <a href="/browse/">table of contents</a>.</p>'
        self.write("/404/", "Page not found", page)
        (self.out / "404" / "index.html").rename(self.out / "404.html")
        (self.out / "404").rmdir()

    def write_all(self):
        global site
        site = self
        for page in (self.index, self.browse, self.attribution, self.bibliography, self.search,
                     self.missing):
            page()
        chapters = self.library.chapters
        jobs = [("chapter", i) for i in range(len(chapters))]
        jobs += [("section", i) for i in range(sum(len(c.sections) for c in chapters))]
        jobs += [("file", i) for i in range(len(self.files))]
        jobs += [("result", i) for i in range(sum(len(s.results) for c in chapters for s in c.sections))]
        with Pool(initializer=_prepare) as pool:
            pool.map(_page, jobs, 32)


def _prepare():
    """The lists a worker takes its pages from; the workers inherit `site`."""
    chapters = site.library.chapters
    sections = [s for c in chapters for s in c.sections]
    site.lists = {"chapter": chapters, "section": sections, "file": site.files,
                  "result": [d for s in sections for d in s.results]}


def _page(job):
    kind, i = job
    getattr(site, f"{kind}_page")(site.lists[kind][i])
