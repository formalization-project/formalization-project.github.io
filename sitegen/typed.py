"""Reads commutative diagrams typed with letters and arrows, such as `X --f--> Y`, into `tikzcd`."""
import re

from .formula import formula

_ARROW = re.compile(r"(?P<head>[-—─]+)\s*(?P<label>[^-—─>→\s]*)\s*[-—─]*(?:>|→)|(?P<right>[⟶→])|(?P<left>[⟵←])")
_MARK = re.compile(r"[|│↓↑]|(?<!\S)v(?!\S)")


class _Row:
    def __init__(self, line):
        spans = [(m.start(), m.end()) for m in _ARROW.finditer(line)]
        self.arrows = [("l" if m["left"] else "r", m["label"] or "") for m in _ARROW.finditer(line)]
        if not spans:
            spans = [(m.start(), m.end()) for m in re.finditer(r"(?<=\S)\s{3,}(?=\S)", line)]
        edges = [0, *(x for span in spans for x in span), len(line)]
        self.objects = [line[a:b].strip() for a, b in zip(edges[::2], edges[1::2])]
        if len(self.arrows) and len(self.arrows) != len(self.objects) - 1:
            raise ValueError
        self.down, self.labels, self.above = "", {}, ""


def _is_mark(line):
    """Whether a line shows vertical arrows: nothing but their marks and labels beside them."""
    return bool(re.match(r"\s*(?:\S{1,3}\s)?\s*(?:[|│↓↑]|v(?:\s|$))", line)) and not _ARROW.search(line)


def tikzcd(text):
    """The diagram as `tikzcd`, or `None` if it is not one."""
    rows, inside, marks, over = [], False, [], ""
    try:
        for line in (l for l in text.split("\n") if l.strip()):
            if _is_mark(line):
                if not rows:
                    return None
                marks = [m.start() for m in _MARK.finditer(line)]
                rest = _MARK.sub(" ", line)
                up = "↑" in line
                rows[-1].down = "u" if up else "d"
                inside = not re.search(r"[↓↑]|(?<!\S)v(?!\S)", line)
            elif inside and not _ARROW.search(line):
                rest = line
            elif not _ARROW.search(line) and (not rows or not re.search(r"\S\s{3,}\S", line)):
                if rows and not rows[-1].down and rows[-1].arrows:
                    rows[-1].above = line.strip()       # a label below the last arrow
                else:
                    over = line.strip()
                continue
            else:
                rows.append(_Row(line))
                rows[-1].above, over, inside = over, "", False
                continue
            for m in re.finditer(r"\S+(?: \S+)*", rest):
                near = min(range(len(marks)), key=lambda k: min(abs(marks[k] - m.start()), abs(marks[k] - m.end())))
                if min(abs(marks[near] - m.start()), abs(marks[near] - m.end())) > 5:
                    over = m[0]
                else:
                    rows[-1].labels[near] = m[0]
        return _tikzcd(rows)
    except ValueError:
        return None


def _tikzcd(rows):
    width = len(rows[0].objects) if rows else 0
    if len(rows) < 2 or width < 2 or any(len(r.objects) != width for r in rows) or not all(r.down for r in rows[:-1]):
        return None

    def tex(value):
        shown = formula(value)
        if not shown:
            raise ValueError
        return shown

    def arrow(direction, label):
        shown = formula(label) if label else ""
        return f'\\arrow[{direction}, "{{{shown}}}"]' if shown else f"\\arrow[{direction}]"
    lines = []
    for i, row in enumerate(rows):
        cells = [tex(x) for x in row.objects]
        for k, (direction, label) in enumerate(row.arrows):
            cells[k + (direction == "l")] += " " + arrow(direction, label or row.above)
        for k in range(width):
            if row.down == "d":
                cells[k] += " " + arrow("d", row.labels.get(k, ""))
            elif i and rows[i - 1].down == "u":
                cells[k] += " " + arrow("u", rows[i - 1].labels.get(k, ""))
        lines.append(" & ".join(cells))
    return "\\begin{tikzcd}" + " \\\\ ".join(lines) + "\\end{tikzcd}"
