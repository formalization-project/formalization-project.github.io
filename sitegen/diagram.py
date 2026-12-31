"""Draws the commutative diagrams (`tikzcd`) of the papers as a grid with arrows."""
import html
import re
from math import hypot

_CELL_W, _CELL_H = 130, 84        # the least size of a cell
_STEP = {"r": (0, 1), "l": (0, -1), "d": (1, 0), "u": (-1, 0)}


def _arrows(source):
    """The arrow commands, each as the options in its bracket."""
    out, i = [], 0
    while (i := source.find("\\arrow[", i)) >= 0:
        j = source.find("[", i) + 1
        depth, k = 0, j
        while k < len(source) and (depth or source[k] != "]"):
            depth += (source[k] == "{") - (source[k] == "}")
            k += 1
        out.append((i, k + 1, source[j:k]))
        i = k
    return out


def _options(text):
    text = " ".join(text.split())
    parts, depth, quoted, last = [], 0, False, 0
    for i, c in enumerate(text):
        quoted ^= c == '"'
        depth += (c == "{") - (c == "}")
        if c == "," and not depth and not quoted:
            parts.append(text[last:i].strip())
            last = i + 1
    return parts + [text[last:].strip()]


def _strip(cell):
    cell = " ".join(cell.split()).removesuffix("\\").strip()
    cell = re.sub(r"\\rlap\{[^{}]*\}", "", cell).strip()
    return cell[1:-1] if re.fullmatch(r"\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}", cell) else cell


def diagram(source):
    body = re.search(r"\\begin\{tikzcd\}(?:\[[^\]]*\])?(.*?)\\end\{tikzcd\}", source, re.S)[1]
    body = body.replace("\\ar[", "\\arrow[")
    arrows, spans, cells = [], _arrows(body), {}
    text, last = "", 0
    for a, b, options in spans:
        text += body[last:a] + f"\x02{len(arrows)}\x02"
        arrows.append(options)
        last = b
    text += body[last:]
    position = {}
    for r, row in enumerate(re.split(r"\\\\", text)):
        for c, cell in enumerate(row.split("&")):
            for n in re.findall(r"\x02(\d+)\x02", cell):
                position[int(n)] = (r, c)
            cell = _strip(re.sub(r"\x02\d+\x02", "", cell))
            if cell:
                cells[r, c] = cell
    height, width = max(r for r, _ in cells) + 1, max(c for _, c in cells) + 1

    def size(p):
        return len(re.sub(r"\\(?:operatorname|mathcal|mathrm|mathbf)\b|\\(?=\w)|[{}^_\s]", "", re.sub(r"\\[a-z]+(?=[\s_^{])", "x", cells.get(p, ""))))
    cell_w = max(_CELL_W, 60 + 9 * max(map(size, cells)))

    def at(r, c):
        return (c + .5) * cell_w, (r + .5) * _CELL_H

    lines, labels = [], []
    for n, options in enumerate(arrows):
        start, end, label, side, bend, middle = position[n], None, "", 1, 0, False
        for o in _options(options):
            if m := re.fullmatch(r"from=(\d+)-(\d+)", o):
                start = int(m[1]) - 1, int(m[2]) - 1
            elif m := re.fullmatch(r"to=(\d+)-(\d+)", o):
                end = int(m[1]) - 1, int(m[2]) - 1
            elif m := re.match(r'"(.*)"\s*(\'|\{?description\}?)?', o, re.S):
                label, side, middle = _strip(m[1]), -1 if m[2] == "'" else 1, "description" in (m[2] or "")
            elif m := re.fullmatch(r"bend\s+(left|right)(?:\s*=\s*\{?(\d+)\}?)?", o):
                bend = (1 if m[1] == "left" else -1) * int(m[2] or 30)
            elif re.fullmatch(r"[rlud]+", o):
                end = tuple(s + sum(_STEP[x][i] for x in o) for i, s in enumerate(start))
        if end is None:
            continue
        (x1, y1), (x2, y2) = at(*start), at(*end)
        d = hypot(x2 - x1, y2 - y1) or 1
        ux, uy = (x2 - x1) / d, (y2 - y1) / d
        nx, ny = uy, -ux                                   # the left side of the arrow
        rx = 26 if abs(uy) > .9 else 24 + 3.2 * min(8, max(len(re.sub(r"\\\w+|[{}^_]", "", cells.get(p, "")))
                                                           for p in (start, end)))
        gap = 20 if abs(uy) > .9 else rx
        off = 26 * bend / 30
        xs, ys, xe, ye = x1 + ux * gap, y1 + uy * gap, x2 - ux * gap, y2 - uy * gap
        shift = 10 * (bend > 0) - 10 * (bend < 0)
        xs, ys, xe, ye = xs + nx * shift, ys + ny * shift, xe + nx * shift, ye + ny * shift
        cx, cy = (xs + xe) / 2 + nx * off, (ys + ye) / 2 + ny * off
        lines.append(f'<path d="M{xs:.0f} {ys:.0f}Q{cx:.0f} {cy:.0f} {xe:.0f} {ye:.0f}" marker-end="url(#a)"/>')
        if label:
            away = 0 if middle else 14 * side
            lx, ly = (xs + xe) / 2 + nx * (off / 2 + away), (ys + ye) / 2 + ny * (off / 2 + away)
            labels.append(f'<span class="m l{" on" if middle else ""}" style="left:{lx:.0f}px;top:{ly:.0f}px">'
                          f"{html.escape(label)}</span>")
    nodes = "".join(f'<span class="m" style="left:{at(r, c)[0]:.0f}px;top:{at(r, c)[1]:.0f}px">'
                    f"{html.escape(cell)}</span>" for (r, c), cell in sorted(cells.items()))
    w, h = width * cell_w, height * _CELL_H
    return (f'<div class="cd"><div style="width:{w}px;height:{h}px"><svg viewBox="0 0 {w} {h}" aria-hidden="true">'
            '<defs><marker id="a" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" '
            'orient="auto"><path d="M1 1L7 4L1 7"/></marker></defs>'
            f'{"".join(lines)}</svg>{nodes}{"".join(labels)}</div></div>')
