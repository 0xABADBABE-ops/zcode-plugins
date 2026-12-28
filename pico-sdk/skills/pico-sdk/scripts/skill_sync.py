#!/usr/bin/env python3
"""skill_sync.py - keep the pico-sdk skill discoverable by agents that read the open Agent Skills
layout, and verify it stays in sync with the ZCode plugin copy.

The plugin's skill directory is the single source of truth:

    <repo>/pico-sdk/skills/pico-sdk/        <- edit here

Two generated mirrors let other agents discover SKILL.md natively:

    <repo>/.agents/skills/pico-sdk/         <- OpenAI Codex CLI and tools following the shared
                                               `.agents/skills` convention
    <repo>/.claude/skills/pico-sdk/         <- Claude Code

The mirrors are byte-for-byte copies. Never edit them; run this script instead.

    python scripts/skill_sync.py            # sync the mirrors from the source
    python scripts/skill_sync.py --check    # verify mirrors are exact and the skill meets the spec
    python scripts/skill_sync.py --json --check

The check also validates the source SKILL.md against the Agent Skills specification
(https://agentskills.io/specification): frontmatter name rules and limits, description length,
name-directory agreement, that every referenced scripts/ references/ assets/ path exists, and that
scripts are syntactically valid Python. Exit code 0 = everything clean, 1 = drift or a spec
violation, 2 = usage error.
"""
from __future__ import annotations

import argparse
import json
import os
import py_compile
import re
import shutil
import sys
from pathlib import Path

SKILL_NAME = "pico-sdk"
MIRROR_AGENTS = ".agents"   # shared convention: Codex CLI, and other tools adopting it
MIRROR_CLAUDE = ".claude"   # Claude Code project skills
SKILL_DESCRIPTION_MAX = 1024  # Agent Skills spec, hard limit
COMPATIBILITY_MAX = 500
SKILL_LINES_RECOMMENDED = 500  # spec recommendation, warning only


class SyncError(Exception):
    pass


# --------------------------------------------------------------------------- layout discovery

def repo_root(start: Path) -> Path:
    """Walk up from `start` until both marketplace.json and the plugin manifest are present."""
    for d in (start, *start.parents):
        if (d / "marketplace.json").is_file() and (d / "pico-sdk" / ".zcode-plugin" / "plugin.json").is_file():
            return d
    raise SyncError(f"not inside the zcode-plugins repository (no marketplace.json above {start})")


def source_skill(root: Path) -> Path:
    s = root / "pico-sdk" / "skills" / SKILL_NAME
    if not (s / "SKILL.md").is_file():
        raise SyncError(f"source skill missing: {s}/SKILL.md")
    return s


def mirrors(root: Path, agents: bool, claude: bool) -> dict[str, Path]:
    out = {}
    if agents:
        out[MIRROR_AGENTS] = root / MIRROR_AGENTS / "skills" / SKILL_NAME
    if claude:
        out[MIRROR_CLAUDE] = root / MIRROR_CLAUDE / "skills" / SKILL_NAME
    return out


# --------------------------------------------------------------------------- sync

def snapshot(directory: Path) -> dict[str, bytes]:
    """Relative path -> bytes for every file under directory. Deterministic: no mtimes involved.
    Interpreter caches are not part of a skill and are skipped."""
    out = {}
    for p in sorted(directory.rglob("*")):
        if p.is_file() and not any(part == "__pycache__" for part in p.parts) and p.suffix != ".pyc":
            out[str(p.relative_to(directory)).replace("\\", "/")] = p.read_bytes()
    return out


def _rmtree_force(directory: Path) -> None:
    def unreadable(_fn, path, _exc):
        os.chmod(path, 0o700)
        if os.path.isdir(path):
            shutil.rmtree(path, onerror=unreadable)
        else:
            os.unlink(path)
    shutil.rmtree(directory, onerror=unreadable)


def _ignored(dirpath: str, names: list[str]) -> set[str]:
    """Interpreter caches are not part of a skill: never copy them into a mirror."""
    return {n for n in names if n == "__pycache__" or n.endswith(".pyc")}


def sync_mirror(source: Path, mirror: Path) -> dict:
    before = snapshot(mirror) if mirror.is_dir() else {}
    if mirror.exists():
        _rmtree_force(mirror)
    shutil.copytree(source, mirror, ignore=_ignored)
    after = snapshot(mirror)
    return {"added": sorted(set(after) - set(before)), "removed": sorted(set(before) - set(after)),
            "changed": sorted(f for f in set(after) & set(before) if after[f] != before[f]),
            "unchanged": sorted(f for f in set(after) & set(before) if after[f] == before[f])}


def sync_all(source: Path, targets: dict[str, Path], check_only: bool) -> list[dict]:
    out = []
    for label, mirror in sorted(targets.items()):
        entry: dict = {"label": label, "path": str(mirror), "ok": False}
        try:
            if check_only:
                diff = compare(source, mirror)
                entry.update(diff, ok=not diff["drift"])
            else:
                entry.update(sync_mirror(source, mirror), ok=True)
        except OSError as e:
            entry["error"] = str(e)
        out.append(entry)
    return out


def compare(source: Path, mirror: Path) -> dict:
    src = snapshot(source)
    if not mirror.is_dir():
        return {"exists": False, "drift": True, "missing": sorted(src)}
    dst = snapshot(mirror)
    drift = []
    for f in sorted(set(src) | set(dst)):
        if f not in dst:
            drift.append(f"missing in mirror: {f}")
        elif f not in src:
            drift.append(f"extra in mirror (edit the source, not the mirror): {f}")
        elif src[f] != dst[f]:
            drift.append(f"differs: {f}")
    return {"exists": True, "drift": bool(drift), "problems": drift}


# --------------------------------------------------------------------------- spec validation

def parse_frontmatter(text: str) -> dict:
    """YAML-lite for the fields the Agent Skills spec defines. Quoted scalars and a flat `metadata:`
    block are handled; anything exotic is reported verbatim for the warning path."""
    if not text.startswith("---"):
        raise SyncError("SKILL.md must start with a --- frontmatter block")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise SyncError("SKILL.md has no closing --- for its frontmatter")
    fm: dict = {"body": parts[2]}
    current = None
    for raw in parts[1].splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith(" ") or line.startswith("\t"):
            if current == "metadata":
                m = re.match(r"^\s+([A-Za-z0-9_-]+):\s*(.*)$", line)
                if m:
                    fm.setdefault("metadata", {})[m.group(1)] = _unquote(m.group(2))
            continue
        m = re.match(r"^([A-Za-z][A-Za-z0-9-]*):\s*(.*)$", line)
        if not m:
            fm.setdefault("unparsed", []).append(line)
            continue
        key, value = m.group(1), _unquote(m.group(2))
        if key == "metadata":
            current = "metadata"
            if value:
                fm["metadata"] = {"<inline>": value}
            else:
                fm.setdefault("metadata", {})
        else:
            current = None
            fm[key] = value
    return fm


def _unquote(v: str) -> str:
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def validate_skill(skill: Path) -> list[dict]:
    """Return problems (severity, message). Empty list = the skill meets the spec."""
    problems: list[dict] = []
    skill_md = skill / "SKILL.md"
    if not skill_md.is_file():
        return [{"severity": "error", "message": f"missing {skill_md.name}"}]
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    try:
        fm = parse_frontmatter(text)
    except SyncError as e:
        return [{"severity": "error", "message": str(e)}]
    body = fm["body"]
    if len(skill_md.read_text(encoding="utf-8").splitlines()) > SKILL_LINES_RECOMMENDED:
        problems.append({"severity": "warning", "message": f"SKILL.md is over {SKILL_LINES_RECOMMENDED} lines (spec recommendation)"})

    name = fm.get("name")
    if name is None:
        problems.append({"severity": "error", "message": "frontmatter has no name"})
    else:
        if not re.fullmatch(r"[a-z0-9-]+", name) or name != name.lower():
            problems.append({"severity": "error", "message": f"name {name!r} must be lowercase letters, digits and hyphens only"})
        elif len(name) > 64:
            problems.append({"severity": "error", "message": f"name is {len(name)} characters; the spec allows at most 64"})
        elif name.startswith("-") or name.endswith("-") or "--" in name:
            problems.append({"severity": "error", "message": f"name {name!r} must not start/end with a hyphen or contain '--'"})
        if name != skill.name:
            problems.append({"severity": "error", "message": f"name {name!r} must match the directory name {skill.name!r}"})

    desc = fm.get("description")
    if not desc:
        problems.append({"severity": "error", "message": "frontmatter has no description"})
    elif len(desc) > SKILL_DESCRIPTION_MAX:
        problems.append({"severity": "error", "message": f"description is {len(desc)} characters; the spec allows at most {SKILL_DESCRIPTION_MAX}"})

    if "compatibility" in fm and len(fm["compatibility"]) > COMPATIBILITY_MAX:
        problems.append({"severity": "error", "message": f"compatibility is over {COMPATIBILITY_MAX} characters"})
    if "metadata" in fm and not isinstance(fm["metadata"], dict):
        problems.append({"severity": "error", "message": "metadata must be a mapping of string keys to string values"})

    for token in re.findall(r"`((?:scripts|references|assets)/[^`\s]+)`", body):
        path = token.split(":")[0]  # allow e.g. `references/foo.md` without anchors
        if not (skill / path).exists():
            problems.append({"severity": "error", "message": f"referenced path does not exist: {path}"})
    for script in sorted((skill / "scripts").glob("*.py")):
        try:
            py_compile.compile(str(script), doraise=True)
        except py_compile.PyCompileError as e:
            problems.append({"severity": "error", "message": f"{script.name} does not compile: {e}"})
    return problems


# --------------------------------------------------------------------------- output

def report(entries: list[dict], problems: list[dict], check_only: bool, as_json: bool) -> int:
    errors = [p for p in problems if p["severity"] == "error"]
    drift = [e for e in entries if not e["ok"]]
    ok = not errors and not drift
    if as_json:
        print(json.dumps({"schema": 1, "ok": ok, "check_only": check_only,
                          "mirrors": entries, "validation": problems}, indent=2))
        return 0 if ok else 1
    for e in entries:
        verb = "checked" if check_only else "synced"
        print(f"[{e['label']}] {verb} -> {e['path']}")
        if e.get("error"):
            print(f"    error: {e['error']}")
        if check_only and e.get("exists") is False:
            print("    mirror missing: run without --check to create it")
        for p in e.get("problems", []):
            print(f"    {p}")
        for item in e.get("added", []) + e.get("changed", []) + e.get("removed", []):
            print(f"    {item}")
    for p in problems:
        print(f"validation {p['severity']}: {p['message']}")
    print("RESULT: " + ("CLEAN" if ok else "DRIFT OR SPEC VIOLATION"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="verify instead of writing; no files are changed")
    ap.add_argument("--no-agents", action="store_true", help="skip the .agents/skills mirror")
    ap.add_argument("--no-claude", action="store_true", help="skip the .claude/skills mirror")
    ap.add_argument("--json", action="store_true", help="print a JSON report")
    args = ap.parse_args(argv)
    try:
        root = repo_root(Path(__file__).resolve())
        source = source_skill(root)
        targets = mirrors(root, not args.no_agents, not args.no_claude)
        problems = validate_skill(source) if args.check else []
        entries = sync_all(source, targets, args.check)
        return report(entries, problems, args.check, args.json)
    except SyncError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
