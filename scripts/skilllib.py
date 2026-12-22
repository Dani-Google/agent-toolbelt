"""Shared helpers for parsing SKILL.md files. Standard library only."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def split_frontmatter(text):
    """Return (dict, body) or raise ValueError."""
    if not text.startswith("---\n"):
        raise ValueError("file must start with a '---' frontmatter line")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("frontmatter is not closed with '---'")
    meta = {}
    for line in text[4:end].splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError(f"bad frontmatter line: {line!r}")
        key, value = line.split(":", 1)
        key = key.strip()
        if key in ("name", "description") and key in meta:
            raise ValueError(f"duplicate frontmatter key '{key}'")
        meta[key] = value.strip()
    return meta, text[end + 5:].lstrip("\n")


def render_cursor_rule(meta, body):
    desc = meta["description"].replace("\\", "\\\\").replace('"', '\\"')
    return f'---\ndescription: "{desc}"\nglobs:\nalwaysApply: false\n---\n\n{body}'


def skill_dirs():
    return sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)
