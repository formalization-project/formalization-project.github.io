#!/usr/bin/env python3
"""Checks a built site against the library: `check.py SOURCE OUT`.

1. every internal link has its page and its anchor;
2. every file of the library has a page with its public declarations;
3. every source that a declaration is tagged with has a page;
4. the pages of the results and of the sections name no Lean code and do not speak of the formalization;
5. no page links to a result of a later chapter, and no file imports one.
"""
import html
import re
import sys
from multiprocessing import Pool
from pathlib import Path
from urllib.parse import unquote


_JARGON = re.compile(r"<code>[^<]*|\b(?:Mathlib|AxiomMath|docstrings?|typeclass|Lean(?! source))\b|\bin (?:any|an arbitrary) universe")


def page(path):
    text = path.read_text(encoding="utf-8")
    body = re.sub(r'<span class="m">.*?</span>|<p class="crumbs">.*?</p>', "", text[text.find("<main>"):], flags=re.S)
    wording = {m[0] for m in _JARGON.finditer(body)} if {"result", "section"} & set(path.parts) else set()
    chapter = re.search(r'<p class="crumbs">.*?<a href="/chapter/[^"]*">(\d+)\. ', text)
    said = re.sub(r"<(nav|header|aside)\b.*?</\1>", "", body, flags=re.S)
    return (set(re.findall(r' id="([^"]*)"', text)), {html.unescape(u) for u in re.findall(r'href="(/[^"]*)"', text)}, wording,
            int(chapter[1]) if chapter else 0, {unquote(html.unescape(u)) for u in re.findall(r'href="(/[^"#]*)', said)})


def source(path):
    """The sources a file tags, its imports, and the last components of the names of its plainly public declarations.

    This reads the file by other means than `sitegen/lean.py`, so that an error there shows.
    """
    text = re.sub(r"/-.*?-/|--[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.S)
    imports = re.findall(r"^(?:public )?(?:meta )?import (?:all )?([\w.]+)", text, re.M)
    tags = set(re.findall(r"\bpaper (\w+) \"", text))
    start = re.search(r"^(?:@\[expose\]\s*)?public (?:noncomputable )?section", text, re.M)
    if not start:
        return tags, set(), imports
    return tags, {n.rstrip(".").rsplit(".", 1)[-1] for n in re.findall(
        r"^(?:theorem|lemma|def|abbrev|structure|class|noncomputable def|noncomputable abbrev) (?!of )([^\s:({\[]+)", text[start.end():], re.M)}, imports


def main():
    library, out = Path(sys.argv[1]) / "library", Path(sys.argv[2])
    pages = sorted(out.rglob("index.html"))
    files = [p for p in sorted(library.rglob("*.lean"))
             if p.relative_to(library).parts[0] != "lean" and "Tags" not in p.relative_to(library).parts]
    with Pool() as pool:
        read = pool.map(page, pages, 100)
        names = pool.map(source, files, 100)
    urls = [("/" + str(p.parent.relative_to(out)) + "/").replace("/./", "/") for p in pages]
    ids = {u: i for u, (i, *_) in zip(urls, read)}
    chapter = {u: r[3] for u, r in zip(urls, read)}
    problems = []
    for url, (_, links, wording, here, said) in zip(urls, read):
        problems += [f"{url}: links to the later {u}" for u in said if 0 < here < chapter.get(u, 0)]
        problems += [f"{url}: not in plain English: {w}" for w in sorted(wording)]
        for link in links:
            target, _, anchor = link.partition("#")
            target = target.partition("?")[0]
            if target.startswith("/static/"):
                good = (out / target[1:]).exists()
            else:
                good = unquote(target) in ids and (not anchor or html.escape(unquote(anchor)) in ids[unquote(target)])
            if not good:
                problems.append(f"{url}: no target for {link}")
    count = 0
    for path, (tags, wanted, imports) in zip(files, names):
        url = "/" + str(path.relative_to(library))[:-5] + "/"
        problems += [f"{url}: imports the later {name}" for name in imports
                     if chapter.get("/" + name.replace(".", "/") + "/", 0) > chapter.get(url, 0)]
        shown = {html.unescape(i).rsplit(".", 1)[-1] for i in ids.get(url, ())}
        count += len(wanted)
        if url not in ids:
            problems.append(f"{url}: no page for this file")
        problems += [f"{url}: {n} is missing" for n in sorted(wanted - shown)]
        problems += [f"{url}: no page for the source {k}" for k in tags if f"/bibliography/{k}/" not in ids]
    print(f"{len(pages)} pages, {sum(len(l) for _, l, *_ in read)} links, {len(files)} files, {count} names: "
          f"{len(problems)} problems")
    print("\n".join(problems[:40]))
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main())
