"""Parse English equipment text copied by the player. No game or clipboard access."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class ModifierText:
    text: str
    kind: str = "plain"
    tier: int | None = None
    name: str | None = None
    fractured: bool = False
    desecrated: bool = False


@dataclass(frozen=True)
class Item:
    rarity: str
    item_class: str | None
    name: str | None
    base_text: str
    item_level: int
    modifiers: tuple[ModifierText, ...]
    flags: tuple[str, ...]
    property_lines: tuple[str, ...] = ()


_HEADER = re.compile(r'\{\s*(?:(Desecrated)\s+)?(Implicit|Prefix|Suffix|Rune|Enchant) Modifier\b(.*)\}', re.I)
_MARKER = re.compile(r'\s*\((implicit|rune|enchant|fractured|desecrated)\)$', re.I)
_FLAGS = {"Corrupted", "Twice Corrupted", "Mirrored", "Unidentified", "Sanctified"}
_RARITIES = {"normal", "magic", "rare", "unique"}


def _modifier_section(lines: list[str]):
    """An advanced header groups all its stat lines into one modifier."""
    pos = 0
    while pos < len(lines):
        line = lines[pos]
        pos += 1
        header = _HEADER.fullmatch(line)
        if header:
            marker_type, kind, details = header.groups()
            desecrated = bool(marker_type)
            tier = re.search(r"\(Tier:\s*(\d+)\)", details, re.I)
            if "tier:" in details.lower() and not tier:
                raise ValueError(f"Unsupported tier in {line}")
            name = re.search(r'"([^"]+)"', details)
            stats = []
            fractured = False
            while pos < len(lines) and not lines[pos].startswith("{"):
                stat = lines[pos]
                marker = _MARKER.search(stat)
                if marker:
                    label = marker[1].lower()
                    if label not in (kind.lower(), "fractured", "desecrated"):
                        break
                    desecrated |= label == "desecrated"
                    fractured |= label == "fractured"
                    stat = stat[:marker.start()]
                stats.append(stat)
                pos += 1
            if not stats:
                raise ValueError(f"Missing stats for {line}")
            if desecrated and kind.lower() not in ("prefix", "suffix"):
                raise ValueError("Expected a desecrated prefix or suffix")
            yield ModifierText("\n".join(stats), kind.lower(),
                               int(tier[1]) if tier else None,
                               name[1] if name else None, fractured, desecrated)
        else:
            marker = _MARKER.search(line)
            label = marker[1].lower() if marker else "plain"
            yield ModifierText(line[:marker.start()] if marker else line,
                               "plain" if label in ("fractured", "desecrated") else label,
                               fractured=label == "fractured", desecrated=label == "desecrated")


def parse_item(text: str) -> Item:
    lines = [line.strip() for line in text.lstrip("\ufeff").splitlines() if line.strip()]
    if not lines or not any(re.fullmatch("-{4,}", line) for line in lines):
        raise ValueError("Paste one complete English item including separator lines")
    sections = [[]]
    for line in lines:
        if re.fullmatch("-{4,}", line):
            sections.append([])
        else:
            sections[-1].append(line)
    header = sections[0].copy()
    item_class = None
    if header and header[0].startswith("Item Class:"):
        item_class = header.pop(0).split(":", 1)[1].strip()
    if not header or not header[0].startswith("Rarity:"):
        raise ValueError("Missing English Rarity header")
    rarity = header.pop(0).split(":", 1)[1].strip().lower()
    if rarity not in _RARITIES or len(header) not in (1, 2) or item_class == "":
        raise ValueError("Expected a Normal, Magic, Rare or Unique equipment header")
    levels = [line for line in lines if line.startswith("Item Level:")]
    if (len(levels) != 1 or levels[0] in header
            or sum(line.startswith("Rarity:") for line in lines) != 1):
        raise ValueError("Expected exactly one item with one Item Level")
    level = re.fullmatch(r"Item Level:\s*(\d+)", levels[0])
    if not level or not 1 <= int(level[1]) <= 2**63 - 1:
        raise ValueError("Invalid Item Level")

    flags = tuple(line for line in lines if line in _FLAGS)
    properties = []
    modifiers = []
    after_level = False
    for section in sections[1:]:
        stats = []
        for line in section:
            if line == levels[0]:
                after_level = True
            elif not after_level:
                properties.append(line)
            elif line not in _FLAGS and not line.startswith("Note:"):
                stats.append(line)
        modifiers.extend(_modifier_section(stats))
    return Item(rarity, item_class, header[0] if len(header) == 2 else None,
                header[-1], int(level[1]), tuple(modifiers), flags, tuple(properties))
