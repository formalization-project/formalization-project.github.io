"""The library as the site shows it: chapters, sections, files and results."""
import importlib.util
import re
import subprocess
import sys
import tomllib
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from multiprocessing import Pool
from pathlib import Path

from . import lean, text
from .places import places

PARTS = "### "
OTHER = "Further results"


@dataclass
class Section:
    title: str
    number: str = ""
    url: str = ""
    files: list = field(default_factory=list)
    results: list = field(default_factory=list)


@dataclass
class Chapter:
    title: str
    area: str = ""
    number: int = 0
    sections: list = field(default_factory=list)

    @property
    def url(self):
        return f"/chapter/{slug(self.title)}/"


@dataclass
class Part:
    number: int
    title: str
    chapters: list


def slug(title):
    title = title.replace("Č", "C").replace("č", "c").replace("é", "e").replace("É", "E")
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def _parse(arguments):
    root, path = arguments
    return lean.parse(path, (root / f"{path}.lean").read_text(encoding="utf-8"))


def _words(name):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name).capitalize()


def _items(tex):
    """The letters or numbers of the labelled items of the lists of a manuscript."""
    out = {}
    for m in re.finditer(r"\\begin\{enumerate\}(?:\[([^\]]*)\])?(.*?)\\end\{enumerate\}", tex, re.S):
        for i, item in enumerate(re.split(r"\\item\b", m[2])[1:]):
            if label := re.match(r"\s*\\label\{([^}]*)\}", item):
                count = (chr(97 + i) if "alph" in (m[1] or "") else ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"][i]
                         if "roman" in (m[1] or "") and i < 10 else str(i + 1))
                out[label[1]] = ("Part", f"({count})")
    return out


def _plain(title):
    """A title without its case, accents, spaces and TeX."""
    title = unicodedata.normalize("NFD", re.sub(r"\\\W|\\[a-zA-Z]+|\$", "", title))
    return re.sub(r"[^a-z0-9]", "", title.lower())


def _field(entry, name):
    """A field of an entry of a BibTeX file."""
    if not (m := re.search(rf"^\s*{name}\s*=\s*([{{\"])", entry, re.M | re.I)):
        return ""
    depth, i = 1, m.end()
    while i < len(entry) and depth:
        depth += {"{": 1, "}": -1}.get(entry[i], 0) if m[1] == "{" else -(entry[i] == '"')
        i += 1
    return " ".join(entry[m.end():i - 1].split())


def _surname(author):
    """The last name of an author of a BibTeX entry."""
    if "," in author:
        name = author.split(",")[0]
    else:
        name = m[1] if (m := re.search(r"\{([^{}\\]+)\}$", author)) else author.split()[-1]
    name = name.replace("\\space", " ")
    name = re.sub(r"\\([^\w\s]|[cuv](?=[\s{]))\s*\{?\\?(\w)\}?", lambda m: m[2] + _MARKS.get(m[1], ""), name)
    return unicodedata.normalize("NFC", re.sub(r"[{}\\]", "", name)).strip()


_MARKS = {"'": "\u0301", "`": "\u0300", '"': "\u0308", "^": "\u0302", "~": "\u0303", "c": "\u0327", "u": "\u0306", "v": "\u030c"}


def _places(tex):
    """The numbers of the labelled sections and equations of a manuscript."""
    out, level, appendix, equation, open_equation = {}, [0, 0, 0], False, 0, False
    by_section = "\\numberwithin{equation}{section}" in tex
    for m in re.finditer(r"\\appendix\b|\\((?:sub)*)section\{|\\(begin|end)\{equation\}|\\label(?:\[[^\]]*\])?\{([^}]*)\}", tex):
        if m[0] == "\\appendix":
            appendix, level = True, [0, 0, 0]
        elif m[1] is not None:
            depth = len(m[1]) // 3
            level[depth:] = [level[depth] + 1] + [0] * (2 - depth)
            equation = 0 if by_section and not depth else equation
        elif m[2]:
            open_equation = m[2] == "begin"
            equation += open_equation
        else:
            first = chr(64 + level[0]) if appendix and level[0] else str(level[0])
            if open_equation:
                out[m[3]] = ("Equation", f"({first}.{equation})" if by_section else f"({equation})")
            elif re.match(r"(?:sub)*sec", m[3]):
                out[m[3]] = ("Section", ".".join([first] + [str(n) for n in level[1:] if n]))
    return out


class Library:
    def __init__(self, source, table, contents, known=None, references=()):
        """`known` is a file with some results of each folder, by which a renamed folder is recognized; `references` are pairs of
        files of which the first cites the second, besides the imports."""
        self.references = references
        self.source = Path(source)
        root = self.source / "library"
        paths = sorted(str(p.relative_to(root))[:-5] for p in root.rglob("*.lean"))
        with Pool() as pool:
            files = pool.map(_parse, [(root, p) for p in paths if not p.startswith("lean/")], 64)
        for f in files:
            f.title = text.title(f.title, f.path)
        self.by_path = {f.path: f for f in files}
        self._order(files)
        self.sources = tomllib.loads((self.source / "sources.toml").read_text(encoding="utf-8"))
        self.sources.pop("Stacks", None)
        self.numbers, self.printed = self._numbers()
        self.cited = self._cited()
        self.proofs = self._proofs()
        self.coverage = self._coverage()
        folders = tomllib.loads(Path(table).read_text(encoding="utf-8"))["folder"]
        self.changes, self.outside, self.moved = [], [], {}
        self.renamed = self._renamed(files, folders, Path(known)) if known else {}
        self.parts = self._contents(self._sorted(files, folders), folders,
                                    tomllib.loads(Path(contents).read_text(encoding="utf-8"))["chapter"])
        self._number()

    def _order(self, files):
        """Numbers the files so that each comes after those it imports."""
        order, state = {}, {}
        for f in files:
            stack = [(f.path, iter(self.by_path[f.path].imports))]
            if state.setdefault(f.path, 0):
                continue
            state[f.path] = 1
            while stack:
                path, rest = stack[-1]
                for name in rest:
                    child = name.replace(".", "/")
                    if child in self.by_path and not state.get(child):
                        state[child] = 1
                        stack.append((child, iter(self.by_path[child].imports)))
                        break
                else:
                    order[path] = len(order)
                    stack.pop()
        self.order = order

    def _cited(self):
        """The key in `sources.toml`, or else the authors and the year, of what each manuscript cites."""
        titles = {_plain(e["title"]): key for key, e in self.sources.items()}
        cited = {}
        for key, entry in self.sources.items():
            if "tex" not in entry:
                continue
            for bib in sorted((self.source / entry["tex"]).parent.glob("*.bib")):
                for m in re.finditer(r"^@\w+\{([^,\s]+),(.*?)(?=^@|\Z)", bib.read_text(encoding="utf-8"), re.S | re.M):
                    names = [_surname(a) for a in re.split(r"\s+and\s+", _field(m[2], "author")) if a.strip()]
                    title, year = _plain(_field(m[2], "title")), _field(m[2], "year")
                    near = [k for t, k in titles.items() if t[:15] == title[:15] and re.search(rf"\D{year[2:]}[a-z]?$", k)]
                    cited[key, m[1]] = titles.get(title) or (near[0] if len(near) == 1 and year else f"{', '.join(names)} {year}".strip())
        return cited

    def _numbers(self):
        """For each label of a manuscript its kind and number, as the library's script computes them."""
        numbers, printed = {}, defaultdict(list)
        for key, entry in self.sources.items():
            if "tex" not in entry:
                continue
            run = subprocess.run([sys.executable, "scripts/source_table.py", entry["tex"]], cwd=self.source,
                                 capture_output=True, text=True, check=True)
            for line in run.stdout.splitlines():
                cells = line.split("\t")
                if line.startswith("#") or cells[0] == "kind":
                    continue
                _, title, number, label, items = cells[:5]
                printed[key].append((title, number, label))
                for name in {label, number} - {"-"}:
                    numbers[key, name] = (title, number)
                for item in items.split(",") if items != "-" else []:
                    name, _, part = item.partition("=")
                    numbers[key, name] = (title, f"{number} {part}")
        return numbers, printed

    def _proofs(self):
        """The printed proofs of the manuscripts: for each key and number the TeX."""
        spec = importlib.util.spec_from_file_location("source_table", self.source / "scripts" / "source_table.py")
        table = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(table)
        begin = re.compile(r"\\begin\{proof\}(?:\[((?:[^\[\]]|\[[^\]]*\])*)\])?")
        proofs = {}
        for key, entry in self.sources.items():
            if "tex" not in entry:
                continue
            tex = (self.source / entry["tex"]).read_text(encoding="utf-8")
            plain = "\n".join(table.strip_comment(line) for line in tex.split("\n"))
            results = [r for r in table.tex_results(tex) if r.stop is not None]
            for m in begin.finditer(plain):
                named = re.findall(r"\\[Cc]ref\{([^},]*)\}", m[1] or "")
                before = [r for r in results if r.stop <= m.start()]
                follows = before and not re.sub(r"\\end\{\w+\}", "", plain[before[-1].stop:m.start()]).strip()
                body = plain[m.end():plain.index("\\end{proof}", m.end())].strip()
                names = [self.numbers.get((key, n), ("", ""))[1].split(" ")[0] for n in named] or (
                    [before[-1].number] if follows else [])
                for name in names:
                    proofs[key, name] = proofs[key, name] + "\n\n" + body if (key, name) in proofs else body
            for label, value in [*_places(plain).items(), *_items(plain).items()]:
                self.numbers.setdefault((key, label), value)
        return proofs

    def _coverage(self):
        """The rows of `results/COVERAGE.md`: for each source its headings and results with status."""
        out, key = defaultdict(list), None
        for line in (self.source / "results" / "COVERAGE.md").read_text(encoding="utf-8").splitlines():
            if m := re.match(r"## (\w+),", line):
                key = m[1]
            elif key and (m := re.match(r"### (.*)", line)):
                out[key].append(("heading", m[1], ""))
            elif key and (m := re.match(r"\| ([^|]+) \| `([^`]+)` \| (\S+) \|", line)):
                out[key].append((m[1].strip(), m[2], m[3]))
        return out

    def _sorted(self, files, table):
        """The files of each section of `sections.toml`, by folder and title, in the order of their imports.  The files of a
        folder that is not there form one section."""
        listed = {c["path"]: [(s[0], [re.compile(p) for p in s[1:]]) for s in c["sections"]] for c in table}
        paths = {**{c: c for c in listed if c not in self.renamed.values()}, **self.renamed}
        by_length, found = sorted(paths, key=lambda c: -len(c)), {}
        for f in sorted(files, key=lambda f: self.order[f.path]):
            folder = next((c for c in by_length if f.path.startswith(c + "/")), None)
            if folder:
                inside = f.path[len(folder) + 1:]
                folder = paths[folder]
                title = self._section(listed[folder], inside, f.title)
            else:
                folder = self._folder(f.path, listed)
                title = _words(folder.rsplit("/", 1)[-1])
                if folder.endswith("/Tags"):
                    self.outside.append(f.path)
                    continue
            f.folder = folder
            found.setdefault((folder, title), []).append(f)
        return found

    @staticmethod
    def _folder(path, listed):
        """The folder that a file outside the listed ones belongs to: that of its chapter in the library."""
        levels = path.split("/")[:-1]
        return "/".join(levels[:3 if any(c.startswith("/".join(levels[:2]) + "/") for c in listed) else 2])

    def _renamed(self, files, table, known):
        """The new names of listed folders that the library no longer has: a folder that is not listed is a listed one when it
        has at least a third of the results that `known` names for that."""
        listed, unknown = [c["path"] for c in table], defaultdict(set)
        gone = {c for c in listed if not (self.source / "library" / c).is_dir()}
        for f in files:
            if not any(f.path.startswith(c + "/") for c in listed):
                unknown[self._folder(f.path, listed)].update(d.name for d in f.decls)
        rows = [line.split("\t") for line in known.read_text(encoding="utf-8").splitlines()] if known.exists() else []
        out = {}
        for folder, names in rows:
            names = names.split()
            if folder in gone and names:
                new, share = max(((u, sum(n in x for n in names)) for u, x in unknown.items()), key=lambda x: x[1], default=("", 0))
                if 3 * share >= len(names) and new not in out:
                    out[new] = folder
                    self.changes.append(f"`{new}` has the results of `{folder}` and keeps its place; "
                                        "write its new name in `sections.toml` and `contents.toml`")
        return out

    def known(self):
        """For each listed folder up to 24 of its results, for `_renamed`."""
        names = defaultdict(list)
        for f in self.by_path.values():
            if hasattr(f, "folder"):
                names[f.folder] += [d.name for d in f.decls if not d.anonymous]
        return "".join(f"{folder}\t{' '.join(sorted(x)[::max(1, len(x) // 24)][:24])}\n" for folder, x in sorted(names.items()))

    @staticmethod
    def _section(sections, path, title):
        for level in range(2):
            for value in (path, title):
                for name, patterns in sections:
                    if len(patterns) > level and patterns[level].search(value):
                        return name
        return OTHER

    def _contents(self, found, table, contents):
        """The parts with their chapters, as `contents.toml` lists them.  What it does not name goes, by machine, to the
        chapter of the rest of its folder, else to the last one that its files build on."""
        titles = {c["path"]: [s[0] for s in c["sections"]] + [OTHER] for c in table}
        chapters, place, whole = [], {}, {}
        for entry in contents:
            chapter = Chapter(entry["title"], entry["area"])
            chapter.part = entry["part"]
            chapters.append(chapter)
            for name in entry["from"]:
                folder, _, title = name.partition("#")
                if not any(k[0] == folder for k in found):
                    self.changes.append(f"`contents.toml` names `{folder}`, which the library does not have")
                elif not title:
                    whole[folder] = chapter
                elif title not in titles.get(folder, ()):
                    self.changes.append(f"`contents.toml` names `{name}`, which is not in `sections.toml`")
                else:
                    place[folder, title] = chapter
        of_file = {f.path: c for k, fs in found.items() if (c := place.get(k) or whole.get(k[0])) for f in fs}
        for key, files in found.items():
            if key in place or key[0] in whole:
                continue
            chapter = next((c for k, c in place.items() if k[0] == key[0]), None) or self._last(files, of_file, chapters) or chapters[-1]
            place[key] = chapter
            self.changes.append(f"`{key[0]}`{f', section “{key[1]}”,' if key[0] in titles else ''} is not in `contents.toml`; "
                                f"it stands in the chapter “{chapter.title}”")
        order = [(e["title"], *n.partition("#")[::2]) for e in contents for n in e["from"]]
        for title, folder, only in order:
            chapter = next(c for c in chapters if c.title == title)
            for name in [only] if only else titles.get(folder, []):
                if (place.get((folder, name)) or whole.get(folder)) is chapter and (folder, name) in found:
                    self._add(chapter, folder, name, found.pop((folder, name)))
        for (folder, name), files in found.items():
            self._add(place.get((folder, name)) or whole[folder], folder, name, files)
        self._in_order(chapters)
        parts = []
        for chapter in chapters:
            if not chapter.sections:
                continue
            chapter.sections.sort(key=lambda s: s.title == OTHER)
            if not parts or parts[-1].title != chapter.part:
                parts.append(Part(len(parts) + 1, chapter.part, []))
            parts[-1].chapters.append(chapter)
        return parts

    def _in_order(self, chapters):
        """Moves files so that no chapter uses a later one, as few and as little as possible.  Ten moved files of one
        section stay together under its title.  Any other joins the section of its new chapter that it is closest to."""
        files = [(f, n, s) for n, c in enumerate(chapters, 1) for s in c.sections for f in s.files]
        index = {f.path: i for i, (f, _, _) in enumerate(files)}
        needs = [[index[p] for name in f.imports if (p := name.replace(".", "/")) in index] for f, _, _ in files]
        homes, weights = [n for _, n, _ in files], [1 + 4 * sum(d.main for d in f.decls) for f, _, _ in files]
        cited = [(index[f], index[g]) for f, g in sorted(self.references) if f in index and g in index]
        found = places(homes, weights, needs, len(chapters), cited)
        near = defaultdict(list)
        for i, others in enumerate(needs):
            for k in others:
                near[i].append(k)
                near[k].append(i)
        title, groups = {i: s.title for i, (_, _, s) in enumerate(files)}, defaultdict(list)
        for i, ((f, home, section), n) in enumerate(zip(files, found)):
            if n != home:
                section.files.remove(f)
                groups[n, home, section.title].append(i)
        self.displaced = sum(map(len, groups.values()))
        loose = []
        for (n, _, name), members in sorted(groups.items()):
            if name != OTHER and (len(members) >= 10 or name in {s.title for s in chapters[n - 1].sections}):
                self._put(chapters[n - 1], name, [files[i][0] for i in members])
            else:
                loose += members
        left = set(loose)
        while left:
            joined = {}
            for i in sorted(left):
                votes = Counter(title[k] for k in near[i] if found[k] == found[i] and k not in left)
                if votes:
                    joined[i] = min(votes, key=lambda name: (name == OTHER, -votes[name], name))
            for i in joined or left:
                title[i] = joined.get(i, OTHER)
                self._put(chapters[found[i] - 1], title[i], [files[i][0]])
            left -= set(joined or left)
        for chapter in chapters:
            chapter.sections = sorted((s for s in chapter.sections if s.files), key=lambda s: s.title == OTHER)

    def _put(self, chapter, title, files):
        """The section of a chapter with this title, with these files added to it."""
        section = next((s for s in chapter.sections if s.title == title), None)
        if not section:
            section = Section(title)
            chapter.sections.append(section)
        section.files = sorted(section.files + files, key=lambda f: self.order[f.path])
        return section

    def _last(self, files, of_file, chapters):
        """The last chapter that gives these files at least a tenth of what they import."""
        votes = Counter(c.title for f in files for name in f.imports if (c := of_file.get(name.replace(".", "/"))))
        return next((c for c in reversed(chapters) if 10 * votes[c.title] >= sum(votes.values()) > 0), None)

    def _add(self, chapter, folder, title, files):
        """Adds files to the section of a chapter with this title."""
        section = self._put(chapter, title, files)
        self.moved[f"/{folder}/section/{slug(title)}/"] = section
        self.moved.setdefault(f"/{folder}/", chapter)

    @property
    def chapters(self):
        return [c for p in self.parts for c in p.chapters]

    def _number(self):
        for n, chapter in enumerate(self.chapters, 1):
            chapter.number = n
            for k, section in enumerate(chapter.sections, 1):
                section.number = f"{n}.{k}"
                section.url = f"{chapter.url}{slug(section.title)}/"
                for f in section.files:
                    f.section, f.chapter = section, chapter
                    for d in f.decls:
                        d.file, d.number = f, ""
                        if d.main:
                            section.results.append(d)
                            d.number = f"{section.number}.{len(section.results)}"

    def forward(self):
        """How many imports lead to a later chapter, and how many there are."""
        pairs = [(f.chapter.number, g.chapter.number) for f in self.by_path.values() if hasattr(f, "chapter")
                 for name in f.imports if hasattr(g := self.by_path.get(name.replace(".", "/")), "chapter")]
        return sum(b > a for a, b in pairs), len(pairs)
