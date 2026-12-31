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


def known(path):
    """The addresses of the last build: by the name of a result, the key of its statement, or "=" and its later name."""
    return dict(line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()) if path.exists() else {}


def pairs(path):
    """The pairs of files of which the first must not stand in an earlier chapter than the second, which it cites."""
    return {tuple(line.split("\t")) for line in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="a checkout of lankp/Formalization-Project")
    parser.add_argument("out", type=Path, help="the folder of the site; it must not exist, or hold an earlier build")
    parser.add_argument("--commit", help="the commit the links to the source point to")
    parser.add_argument("--report", type=Path, help="write the citations without a result to this file; empty if none")
    parser.add_argument("--remember", action="store_true", 
                        help="write `folders.tsv` and `addresses.tsv`, by which renamed folders and results are recognized")
    options = parser.parse_args()
    commit = options.commit or subprocess.run(["git", "rev-parse", "HEAD"], cwd=options.source, check=True,
                                              capture_output=True, text=True).stdout.strip()
    if options.out.exists() and not (options.out / ".site").exists():
        parser.error(f"{options.out} exists and is not an earlier build")
    before = pairs(HERE / "references.tsv")
    while True:                            # again, when a page links to a later chapter: then the cited file must stand earlier
        if options.out.exists():
            shutil.rmtree(options.out)
        options.out.mkdir(parents=True)
        (options.out / ".site").touch()
        shutil.copytree(HERE / "static", options.out / "static")
        library = Library(options.source, HERE / "sections.toml", HERE / "contents.toml", HERE / "folders.tsv", before)
        site = Site(library, commit, options.out, results(HERE / "results.tsv"),
                    sentences(HERE / "sentences.tsv"), proofs(HERE / "proofs"), known(HERE / "addresses.tsv"))
        report = site.report()
        site.write_all()
        links, later = site.references()
        if later <= before:
            break
        before |= later
    settled = site.settle()

    files = site.files
    print(f"{len(files)} files, {sum(len(f.decls) for f in files)} public declarations, "
          f"{sum(d.main for f in files for d in f.decls)} main results, {len(library.chapters)} chapters, "
          f"{sum(len(c.sections) for c in library.chapters)} sections")
    if report:
        print(report)
    if options.remember:
        (HERE / "folders.tsv").write_text(library.known(), encoding="utf-8")
        (HERE / "references.tsv").write_text("".join(f"{f}\t{g}\n" for f, g in sorted(before & links)), encoding="utf-8")
        (HERE / "addresses.tsv").write_text("".join(f"{n}\t{k}\n" for n, k in sorted(site.addresses.items())), encoding="utf-8")
    if options.report:
        options.report.write_text(report, encoding="utf-8")
    print(f"under “{OTHER}”: {sum(len(s.files) for c in library.chapters for s in c.sections if s.title == OTHER)}")
    print("imports from a later chapter: {} of {}; pages with a citation of one put in words: {}".format(*library.forward(), settled))
    print(f"files moved for this: {library.displaced}")
    if library.outside:
        print("files in no chapter:", ", ".join(library.outside))


if __name__ == "__main__":
    multiprocessing.set_start_method("fork")
    main()
