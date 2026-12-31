"""The place of each file in the order of the chapters: no file may import one that stands later."""
from collections import defaultdict, deque


def places(homes, weights, imports, count, cited=(), limit=1000):
    """For each file a chapter from 1 to `count`, not before the chapter of any file that it imports.  Of all such choices it is
    one with the least sum, over the files, of the weight times the number of chapters between the choice and the home.

    `imports` lists for each file the files that it imports.  The files that stand after chapter `k` are, for each `k`, one side
    of a minimal cut, and these sides are nested.

    `cited` are pairs of files of which the first cites the second.  They count as imports, except where that alone could cost
    more than `limit`."""
    users = defaultdict(list)
    for f, needs in enumerate(imports):
        for g in needs:
            users[g].append(f)
    light = [(f, g) for f, g in cited if limit >= min(
        sum(weights[x] * max(0, homes[g] - homes[x]) for x in _reach([f], users)),
        sum(weights[x] * max(0, homes[x] - homes[f]) for x in _reach([g], imports)))]
    imports = [list(needs) for needs in imports]
    for f, g in light:
        imports[f].append(g)
        users[g].append(f)
    out = [1] * len(homes)
    for k in range(1, count):
        for f in _after(k, homes, weights, imports, users):
            out[f] += 1
    return out


def _reach(start, edges):
    seen, stack = set(start), list(start)
    while stack:
        for g in edges[stack.pop()]:
            if g not in seen:
                seen.add(g)
                stack.append(g)
    return seen


def _after(k, homes, weights, imports, users):
    """The files after chapter `k`: the later side of the minimal cut."""
    late = [f for f, home in enumerate(homes) if home > k]
    early = [f for f, home in enumerate(homes) if home <= k]
    inside = _reach(late, users) & _reach(early, imports)       # the files between a late file and an early one that needs it
    spare = {f: weights[f] for f in inside}                     # what is left of the edges to the two ends
    back = {f: defaultdict(int) for f in inside}                # the flow into a file, by the file that it comes from
    ahead = {f: [g for g in users[f] if g in inside] for f in inside}
    sources = [f for f in inside if homes[f] > k]
    while True:
        level, queue = {f: 0 for f in sources if spare[f]}, deque(f for f in sources if spare[f])
        found = False
        while queue:
            f = queue.popleft()
            found = found or (homes[f] <= k and spare[f] > 0)
            for g in ahead[f] + [g for g, flow in back[f].items() if flow]:
                if g not in level:
                    level[g] = level[f] + 1
                    queue.append(g)
        if not found:
            return {f for f in late if f not in inside} | set(level)
        edges = {f: iter(ahead[f] + [g for g, flow in back[f].items() if flow]) for f in level}
        for source in sources:
            while spare[source] and source in level:
                path = [source]
                while path and not (homes[path[-1]] <= k and spare[path[-1]]):
                    step = next((g for g in edges[path[-1]] if level.get(g) == level[path[-1]] + 1), None)
                    if step is None:
                        level.pop(path.pop())
                    else:
                        path.append(step)
                if not path:
                    break
                flow = min(spare[source], spare[path[-1]],
                           *(back[f][g] for f, g in zip(path, path[1:]) if back[f][g] and g not in users[f]))
                spare[source] -= flow
                spare[path[-1]] -= flow
                for f, g in zip(path, path[1:]):
                    undone = min(flow, back[f][g])
                    back[f][g] -= undone
                    back[g][f] += flow - undone
                edges.update({f: iter(ahead[f] + [g for g, x in back[f].items() if x]) for f in path})
