"""Contour lines cut between horizontal strips of the grid, then stitched again.

Each strip is contoured on its own (so on its own core and with its own memory), over its rows
and a few more on both sides. A line crossing a seam is then known in two or three strips, with the
same vertices where they overlap. So that every piece of it is kept once, a segment (two
consecutive vertices) belongs to the strip that holds its lower end, and a strip keeps the runs of
segments that are its own. The runs of neighbouring strips share their end vertex exactly, which
is what `stitch` joins on: no tolerance, no clipping, so no shift at a seam.
"""
import bisect


def owner(bounds, point):
    """The strip a vertex is in: `bounds` are the y values (ascending) where one strip ends and the next begins."""
    return bisect.bisect_right(bounds, point[1])


def segment_owner(bounds, a, b):
    return owner(bounds, a if (a[1], a[0]) <= (b[1], b[0]) else b)


def runs(bounds, strip, points):
    """The pieces of a line that belong to `strip`: (points, cut at the start, cut at the end).

    A piece cut at an end goes on in another strip; one cut nowhere is a whole line (open or closed).
    """
    n = len(points) - 1
    mine = [segment_owner(bounds, points[i], points[i + 1]) == strip for i in range(n)]
    if not any(mine):
        return []
    closed = points[0] == points[-1]
    if closed and all(mine):
        return [(points, False, False)]
    if closed:  # a ring starts where one of its runs does, so that no run goes round the start
        s = next(i for i in range(n) if mine[i] and not mine[i - 1])
        points, mine = points[s:-1] + points[: s + 1], mine[s:] + mine[:s]
    found, i = [], 0
    while i < n:
        if not mine[i]:
            i += 1
            continue
        j = i
        while j < n and mine[j]:
            j += 1
        found.append((points[i : j + 1], i > 0 or closed, j < n or closed))
        i = j
    return found


# Two strips compute a shared vertex from the same values but from different origins: the last bits of
# its coordinates can differ. Ends closer than this (in the units of the grid, metres) are the same vertex.
SAME_VERTEX = 0.01


def stitch(partial):
    """Joins the runs cut at a seam: [(ele, points, cut_start, cut_end)] to [(ele, points)].

    A run's cut end is the same vertex as one cut end of another run of the same elevation. A run left
    with no partner is returned as it is, and counted in `stitch.alone`.
    """
    refs = [(ele, points[0], points[-1], cut_start, cut_end, points) for ele, points, cut_start, cut_end in partial]
    return list(stitch_refs(refs, lambda points: points))


def stitch_refs(partial, load):
    """Like `stitch`, for runs that are not in memory: [(ele, first vertex, last vertex, cut_start, cut_end, ref)].

    Only the two ends of a run are kept here; `load(ref)` gives its vertices when the run is joined,
    and the lines come out one at a time. What is held at once is the ends of every run cut at a seam
    and the vertices of the one line being joined, not the vertices of all the runs.
    """
    stitch.alone = 0
    stitch.lonely = []
    cells = {}  # (elevation, cell of 1 cm) -> [(run, end, point)]
    for index, (ele, first, last, cut_start, cut_end, _) in enumerate(partial):
        for end, cut in ((0, cut_start), (1, cut_end)):
            if cut:
                point = first if end == 0 else last
                cells.setdefault((ele, round(point[0] * 100), round(point[1] * 100)), []).append((index, end, point))

    def partner(ele, point, mine):
        cx, cy = round(point[0] * 100), round(point[1] * 100)
        for dx in (0, -1, 1):
            for dy in (0, -1, 1):
                for index, end, other in cells.get((ele, cx + dx, cy + dy), ()):
                    if (index, end) != mine and abs(other[0] - point[0]) < SAME_VERTEX and abs(other[1] - point[1]) < SAME_VERTEX:
                        return index, end
        return None

    used = set()

    def follow(start, reverse):
        """From a run, in one direction, on through every run it meets; returns the vertices."""
        ele, _, _, cut_start, cut_end, ref = partial[start]
        index = start
        used.add(index)
        points = list(reversed(load(ref))) if reverse else list(load(ref))
        cut = cut_start if reverse else cut_end
        mine = (index, 0 if reverse else 1)
        while cut:
            found = partner(ele, points[-1], mine)
            if found is None:
                if points[0] != points[-1]:
                    stitch.alone += 1
                    stitch.lonely.append((ele, points[-1]))
                break
            index, end = found
            if index == start or index in used:
                break
            used.add(index)
            _, _, _, cut_start, cut_end, ref = partial[index]
            reverse = end == 1
            more = list(reversed(load(ref))) if reverse else list(load(ref))
            cut = cut_start if reverse else cut_end
            mine = (index, 0 if reverse else 1)
            points += more[1:]
        return points

    # Open lines first, from an end that is not cut; what is left are rings.
    for start, (ele, _, _, cut_start, cut_end, _) in enumerate(partial):
        if start not in used and not (cut_start and cut_end):
            yield ele, follow(start, reverse=cut_start)
    for start, (ele, _, _, _, _, _) in enumerate(partial):
        if start not in used:
            yield ele, follow(start, reverse=False)


stitch.alone = 0
stitch.lonely = []
