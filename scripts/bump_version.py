"""Bump semantic version across VERSION, pyproject.toml, manifests, and SKILL.md."""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def compute_next(current: str, mode: str) -> str:
    """Return bumped major.minor.patch string."""
    parts = [int(x) for x in current.strip().split(".")]
    if len(parts) != 3:
        raise ValueError(f"Invalid semver: {current}")
    major, minor, patch = parts
    if mode == "major":
        return f"{major + 1}.0.0"
    if mode == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def apply_version(new_ver: str):
    """Synchronize new_ver across all repository metadata files."""
    (ROOT / "VERSION").write_text(new_ver + "\n", encoding="utf-8")

    pyproject = ROOT / "pyproject.toml"
    py_txt = re.sub(
        r'(^version\s*=\s*")[^"]+(")',
        rf"\g<1>{new_ver}\2",
        pyproject.read_text(encoding="utf-8"),
        count=1,
        flags=re.MULTILINE,
    )
    pyproject.write_text(py_txt, encoding="utf-8")

    for manifest in (ROOT / "plugin.json", ROOT / ".claude-plugin" / "plugin.json"):
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["version"] = new_ver
        manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    for skill_file in (ROOT / "SKILL.md", ROOT / ".agents" / "skills" / "shortvideo" / "SKILL.md"):
        if skill_file.exists():
            s_txt = re.sub(
                r"(^version:\s*).*$",
                rf"\g<1>{new_ver}",
                skill_file.read_text(encoding="utf-8"),
                count=1,
                flags=re.MULTILINE,
            )
            skill_file.write_text(s_txt, encoding="utf-8")

    rules_root = ROOT / "RULES.md"
    rules_agent = ROOT / ".agents" / "skills" / "shortvideo" / "RULES.md"
    if rules_root.exists() and rules_agent.parent.exists():
        rules_agent.write_text(rules_root.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Bump ShortVideo semantic version.")
    parser.add_argument("--part", choices=["major", "minor", "patch"], default="patch")
    parser.add_argument("--commit-message", default="", help="Optional commit message with [major] or [minor] override")
    args = parser.parse_args()

    mode = args.part
    msg = args.commit_message.lower()
    if "[major]" in msg:
        mode = "major"
    elif "[minor]" in msg:
        mode = "minor"

    current = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    nxt = compute_next(current, mode)
    apply_version(nxt)
    print(nxt)


if __name__ == "__main__":
    main()
