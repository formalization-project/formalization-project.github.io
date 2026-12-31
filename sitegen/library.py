"""The library as the site shows it: chapters, sections, files and results."""
import re
import subprocess
import sys
import tomllib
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
