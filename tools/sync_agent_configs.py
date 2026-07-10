# -*- coding: utf-8 -*-
"""Generate Claude and Codex agent configs from one canonical JSON source."""

import argparse
import json
import sys
from pathlib import Path


SOURCE = Path("agents/source/agents.json")
MANAGED_OUTPUTS = (
    (Path(".claude") / "agents", ".md"),
    (Path(".codex") / "agents", ".toml"),
)


def _instructions_text(value):
    if isinstance(value, list):
        return "\n".join(str(line) for line in value).rstrip() + "\n"
    return str(value).rstrip() + "\n"


def _toml_string(value):
    text = str(value)
    if "'''" in text:
        text = text.replace("'''", "'''\"'\"'''")
    return "'''\n" + text.rstrip() + "\n'''"


def _claude_content(agent):
    lines = ["---"]
    lines.append(f"name: {agent['name']}")
    lines.append(f"description: {agent['description']}")
    if agent.get("tools"):
        lines.append("tools: " + ", ".join(agent["tools"]))
    if agent.get("model"):
        lines.append(f"model: {agent['model']}")
    lines.append("---")
    lines.append(_instructions_text(agent.get("instructions", "")).rstrip())
    return "\n".join(lines).rstrip() + "\n"


def _codex_content(agent):
    lines = [
        f'name = {json.dumps(agent["name"], ensure_ascii=False)}',
        f'description = {json.dumps(agent["description"], ensure_ascii=False)}',
        "developer_instructions = " + _toml_string(_instructions_text(agent.get("instructions", ""))),
    ]
    return "\n".join(lines).rstrip() + "\n"


def _write_or_check(path, content, check, drift):
    if check:
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != content:
            drift.append(str(path))
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def _managed_paths(root, extension):
    for dir_rel, ext in MANAGED_OUTPUTS:
        if ext != extension:
            continue
        dir_path = root / dir_rel
        if not dir_path.exists():
            continue
        for path in sorted(dir_path.glob(f"*{ext}")):
            if path.is_file():
                yield path


def _sync_managed_orphans(root, expected_names, check, drift):
    expected_by_extension = {
        ".md": {f"{name}.md" for name in expected_names},
        ".toml": {f"{name}.toml" for name in expected_names},
    }
    for dir_rel, ext in MANAGED_OUTPUTS:
        dir_path = root / dir_rel
        for path in _managed_paths(root, ext):
            if path.name in expected_by_extension[ext]:
                continue
            if check:
                drift.append(str(path))
            else:
                path.unlink()


def generate(root=None, check=False):
    root = Path(root or Path.cwd())
    source_path = root / SOURCE
    data = json.loads(source_path.read_text(encoding="utf-8"))
    drift = []
    expected_names = []
    seen = set()
    for agent in data.get("agents", []):
        name = agent["name"]
        if name in seen:
            raise ValueError(f"duplicate agent name: {name}")
        seen.add(name)
        expected_names.append(name)
        _write_or_check(root / ".claude" / "agents" / f"{name}.md", _claude_content(agent), check, drift)
        _write_or_check(root / ".codex" / "agents" / f"{name}.toml", _codex_content(agent), check, drift)
    _sync_managed_orphans(root, expected_names, check, drift)
    if check and drift:
        for path in sorted(dict.fromkeys(drift)):
            print(f"DRIFT {path}")
        return 1
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--root", default=".")
    args = ap.parse_args(argv)
    return generate(Path(args.root), check=args.check)


if __name__ == "__main__":
    sys.exit(main())
