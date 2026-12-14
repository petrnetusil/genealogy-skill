"""Kekulé / Ahnentafel numbering — single source of truth for line and branch math.

Person 1 = root person, father of person k = 2k, mother = 2k + 1.
Line (LINES in data/people.py) = ancestor at one fixed generation derived from the keys
of LINES for the given site (full tree and sub-sites may place lines at different generations).
Sub-site = branch rooted at `root`, renumbered so that `root` becomes 1.
Used by export_web.py, site_variants.py, fan_chart.py, check.py, info.py, etc.
"""

# Line colors in the order of LINES keys; the first 8 match v0.1.0 (generations 3, keys 8-15),
# and 8 more extend the palette for 16-line trees (generation 4, keys 16-31).
LINE_PALETTE = [
    "#D49A3E", "#CF6F52", "#C46482", "#8F7CC0",
    "#5E93C8", "#4FA48F", "#7FAA55", "#B9A93E",
    "#B07A4F", "#D0815F", "#A86A9E", "#6F86C9",
    "#4C9DB3", "#5FA57A", "#98A04A", "#C48F3A",
]


def gen(k):
    """Generation of person k: 1 -> 0, 2-3 -> 1, 4-7 -> 2 ..."""
    return k.bit_length() - 1


def line_gen(LINES):
    """Generation at which lines (LINES) sit for the given site. Defaults to 3 when empty."""
    g = {gen(k) for k in LINES}
    if len(g) > 1:
        raise ValueError(f"lines (LINES) lie on different generations: {sorted(LINES)}")
    return g.pop() if g else 3


def line_of(k, rg):
    """Line number for person k (ancestor at generation rg), or None for people younger than rg."""
    g = gen(k)
    return k >> (g - rg) if g >= rg else None


def in_branch(k, root):
    """Return True if person k is `root` or one of their ancestors."""
    d = gen(k) - gen(root)
    return d >= 0 and (k >> d) == root


def renumber(k, root):
    """Renumber person k (in `root`'s branch) for a sub-site where `root` becomes person 1."""
    d = gen(k) - gen(root)
    if d < 0 or (k >> d) != root:
        raise ValueError(f"person {k} is not in branch {root}")
    return (1 << d) | (k & ((1 << d) - 1))


def old_number(k, root):
    """Inverse of renumber: original Kekulé number in the full tree from a sub-site number."""
    d = gen(k)
    return (root << d) | (k & ((1 << d) - 1))


def neutral_people(root):
    """People outside the branch allowed on a sub-site document: the path from person 1 to `root`
    (excluding `root`) and the sibling of each step on that path (the other parent).
    root=2 -> {1, 3}; root=4 -> {1, 2, 3, 5}.
    """
    res, c = set(), root
    while c > 1:
        res.add(c ^ 1)
        c >>= 1
        res.add(c)
    return res


def side(k, rg=None):
    """0 = father's side, 1 = mother's side (generation-1 bit), None for person 1."""
    g = gen(k)
    return (k >> (g - 1)) & 1 if g >= 1 else None


def line_colors(LINES):
    """Color for every possible line at line_gen(LINES) by slot position (8 or 16 = first color),
    so adding or omitting a line never shifts the colors of existing lines.
    """
    rg = line_gen(LINES)
    return {k: LINE_PALETTE[(k - (1 << rg)) % len(LINE_PALETTE)] for k in range(1 << rg, 2 << rg)}
