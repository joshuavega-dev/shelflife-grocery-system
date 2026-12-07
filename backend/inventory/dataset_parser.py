"""Pure-python parser for the Expirivent plain-text dataset."""
SECTIONS = {"PRODUCTS": 7, "BATCHES": 5, "HISTORY": 5}  # section -> expected field count


def parse_sections(text):
    """Return {section: [(line_number, [fields...]), ...]}."""
    result = {name: [] for name in SECTIONS}
    lines = text.splitlines()
    current = None
    for i, raw in enumerate(lines):
        line = raw.strip()
        if not line or set(line) == {"="}:
            continue
        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if nxt and set(nxt) == {"="}:  # a heading is underlined with =====
            current = line if line in SECTIONS else None
            continue
        if current is None or line.startswith("Fields:"):
            continue
        result[current].append((i + 1, [p.strip() for p in line.split("|")]))
    return result
