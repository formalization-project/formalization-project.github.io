#!/usr/bin/env python3
"""Builds the site from a checkout of the library: `build.py SOURCE OUT [--commit SHA]`.

It reads the Lean files as text, so neither Lean nor a build of the library is needed.
"""
import argparse
import multiprocessing
import re
import shutil
import subprocess
from pathlib import Path

from sitegen.library import OTHER, Library
from sitegen.pages import Site

HERE = Path(__file__).resolve().parent


def results(path):
    """The rows of `results.tsv`: what stands for a tag that no declaration of the library carries."""
    rows = [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]
    return {tag: (kind, target, phrase) for tag, kind, target, phrase in rows}


def sentences(path):
    """The rows of `sentences.tsv`: what stands for a sentence that names Lean code."""
    rows = [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]
    return {key: sentence for key, _, sentence in rows}


def proofs(folder):
    """The proofs in the files of `proofs/`: by name, the key of the statement that is proved, and the text."""
    found = {}
    for path in sorted(folder.rglob("*.md")):
        for part in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
            head, body = part.split("\n", 1)
            name, key = head.split()
            if name in found:
                raise SystemExit(f"{path}: two proofs of {name}")
            found[name] = (key, body.strip())
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="a checkout of lankp/Formalization-Project")
    parser.add_argument("out", type=Path, help="the folder of the site; it must not exist, or hold an earlier build")
    parser.add_argument("--commit", help="the commit the links to the source point to")
    parser.add_argument("--report", type=Path, help="write the citations without a result to this file; empty if none")
    options = parser.parse_args()
    commit = options.commit or subprocess.run(["git", "rev-parse", "HEAD"], cwd=options.source, check=True,
                                              capture_output=True, text=True).stdout.strip()
    if options.out.exists():
        if not (options.out / ".site").exists():
            parser.error(f"{options.out} exists and is not an earlier build")
        shutil.rmtree(options.out)
    options.out.mkdir(parents=True)
    (options.out / ".site").touch()
    shutil.copytree(HERE / "static", options.out / "static")
    library = Library(options.source, HERE / "sections.toml")
    site = Site(library, commit, options.out, results(HERE / "results.tsv"),
                sentences(HERE / "sentences.tsv"), proofs(HERE / "proofs"))
    report = site.report()
    site.write_all()

    files = site.files
    print(f"{len(files)} files, {sum(len(f.decls) for f in files)} public declarations, "
          f"{sum(d.main for f in files for d in f.decls)} main results, {len(library.chapters)} chapters, "
          f"{sum(len(c.sections) for c in library.chapters)} sections")
    if report:
        print(report)
    if options.report:
        options.report.write_text(report, encoding="utf-8")
    print(f"under “{OTHER}”: {sum(len(s.files) for c in library.chapters for s in c.sections if s.title == OTHER)}")
    if library.unlisted:
        print("chapters without sections in sections.toml:", ", ".join(library.unlisted))
    if library.outside:
        print("files in no chapter:", ", ".join(library.outside))


if __name__ == "__main__":
    multiprocessing.set_start_method("fork")
    main()
