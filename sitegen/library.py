"""The library as the site shows it: chapters, sections, files and results."""
import importlib.util
import re
import subprocess
import sys
import tomllib
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from multiprocessing import Pool
from pathlib import Path

from . import lean, text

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
    folder: str
    title: str
    group: str
    number: int = 0
    sections: list = field(default_factory=list)

    @property
    def url(self):
        return f"/{self.folder}/"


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
    def __init__(self, source, table):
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
        self.parts = self._parts(tomllib.loads(Path(table).read_text(encoding="utf-8"))["chapter"])
        self._place(files)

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

    def _parts(self, table):
        """The parts and their chapters, from `FORMALIZATION.md` and the table of sections."""
        lines = (self.source / "FORMALIZATION.md").read_text(encoding="utf-8").splitlines()
        parts, folders = [], {}
        for line in lines:
            if m := re.match(r"\| (\d+) \| \[([^\]]+)\]\(library/(\w+)/\)", line):
                part = Part(int(m[1]), m[2], [])
                parts.append(part)
                folders[m[3]] = part
        listed = [c["folder"] for c in table]
        extra = []
        for line in lines:
            if m := re.match(r"\| \[`[^`]+`\]\(library/([^)]+?)/?\)", line):
                folder = m[1]
                covered = any(folder == c or folder.startswith(c + "/") and "/" in c for c in listed)
                if not covered and not folder.endswith("/Tags"):
                    extra.append({"folder": folder, "title": _words(folder.rsplit("/", 1)[-1]), "sections": []})
        self.unlisted = [c["folder"] for c in extra]
        for entry in table + extra:
            if not (self.source / "library" / entry["folder"]).is_dir():
                continue
            part = folders[entry["folder"].split("/")[0]]
            chapter = Chapter(entry["folder"], entry["title"], entry.get("group", ""))
            chapter.patterns = [[re.compile(p) for p in s[1:]] for s in entry["sections"]]
            chapter.sections = [Section(s[0]) for s in entry["sections"]] + [Section(OTHER)]
            part.chapters.append(chapter)
        return parts

    @property
    def chapters(self):
        return [c for p in self.parts for c in p.chapters]

    def _section(self, chapter, f):
        path = f.path[len(chapter.folder) + 1:]
        for level in range(2):
            for value in (path, f.title):
                for section, patterns in zip(chapter.sections, chapter.patterns):
                    if len(patterns) > level and patterns[level].search(value):
                        return section
        return chapter.sections[-1]

    def _place(self, files):
        by_length = sorted(self.chapters, key=lambda c: -len(c.folder))
        self.outside = []
        for f in sorted(files, key=lambda f: self.order[f.path]):
            chapter = next((c for c in by_length if f.path.startswith(c.folder + "/")), None)
            if chapter:
                self._section(chapter, f).files.append(f)
            else:
                self.outside.append(f.path)
        for n, chapter in enumerate(self.chapters, 1):
            chapter.number = n
            chapter.sections = [s for s in chapter.sections if s.files]
            for k, section in enumerate(chapter.sections, 1):
                section.number = f"{n}.{k}"
                section.url = f"{chapter.url}section/{slug(section.title)}/"
                for f in section.files:
                    f.section, f.chapter = section, chapter
                    for d in f.decls:
                        d.file, d.number = f, ""
                        if d.main:
                            section.results.append(d)
                            d.number = f"{section.number}.{len(section.results)}"
