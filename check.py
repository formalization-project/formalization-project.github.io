#!/usr/bin/env python3
"""Checks a built site against the library: `check.py SOURCE OUT`.

1. every internal link has its page and its anchor;
2. every file of the library has a page with its public declarations;
3. every source that a declaration is tagged with has a page.
"""
import html
import re
import sys
from multiprocessing import Pool
from pathlib import Path
from urllib.parse import unquote


def page(path):
    text = path.read_text(encoding="utf-8")
    return set(re.findall(r' id="([^"]*)"', text)), {html.unescape(u) for u in re.findall(r'href="(/[^"]*)"', text)}


def source(path):
    """The sources a file tags, and the last components of the names of its plainly public declarations.

    This reads the file by other means than `sitegen/lean.py`, so that an error there shows.
    """
    text = re.sub(r"/-.*?-/|--[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.S)
    tags = set(re.findall(r"\bpaper (\w+) \"", text))
    start = re.search(r"^(?:@\[expose\]\s*)?public (?:noncomputable )?section", text, re.M)
    if not start:
        return tags, set()
    return tags, {n.rstrip(".").rsplit(".", 1)[-1] for n in re.findall(
        r"^(?:theorem|lemma|def|abbrev|structure|class|noncomputable def|noncomputable abbrev) (?!of )([^\s:({\[]+)", text[start.end():], re.M)}


def main():
    library, out = Path(sys.argv[1]) / "library", Path(sys.argv[2])
    pages = sorted(out.rglob("index.html"))
    files = [p for p in sorted(library.rglob("*.lean"))
             if p.relative_to(library).parts[0] != "lean" and "Tags" not in p.relative_to(library).parts]
    with Pool() as pool:
        read = pool.map(page, pages, 100)
        names = pool.map(source, files, 100)
    urls = [("/" + str(p.parent.relative_to(out)) + "/").replace("/./", "/") for p in pages]
    ids = {u: i for u, (i, _) in zip(urls, read)}
    problems = []
    for url, (_, links) in zip(urls, read):
        for link in links:
            target, _, anchor = link.partition("#")
            target = target.partition("?")[0]
            if target.startswith("/static/"):
                good = (out / target[1:]).exists()
            else:
                good = target in ids and (not anchor or html.escape(unquote(anchor)) in ids[target])
            if not good:
                problems.append(f"{url}: no target for {link}")
    count = 0
    for path, (tags, wanted) in zip(files, names):
        url = "/" + str(path.relative_to(library))[:-5] + "/"
        shown = {html.unescape(i).rsplit(".", 1)[-1] for i in ids.get(url, ())}
        count += len(wanted)
        if url not in ids:
            problems.append(f"{url}: no page for this file")
        problems += [f"{url}: {n} is missing" for n in sorted(wanted - shown)]
        problems += [f"{url}: no page for the source {k}" for k in tags if f"/bibliography/{k}/" not in ids]
    print(f"{len(pages)} pages, {sum(len(l) for _, l in read)} links, {len(files)} files, {count} names: "
          f"{len(problems)} problems")
    print("\n".join(problems[:40]))
    return bool(problems)


if __name__ == "__main__":
    sys.exit(main())
