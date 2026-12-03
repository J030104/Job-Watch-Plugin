"""Validate distributable structure and reject sensitive publication artifacts.

No network calls, writes or account access. Test UUIDs and .test URLs are
explicit fictional fixtures, never destination bindings or employer evidence.
"""
import ast
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "job-watch"


def check():
    marketplace = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
    assert marketplace["name"] == "job-watch-plugins"
    entry, = marketplace["plugins"]
    assert entry["name"] == "job-watch"
    assert entry["source"] == {"source": "local", "path": "./plugins/job-watch"}
    assert entry["policy"] == {"installation": "AVAILABLE", "authentication": "ON_USE"}
    assert entry["category"] == "Productivity"
    root = json.loads((PLUGIN / "plugin.json").read_text())
    overlay = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text())
    assert root["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert root["name"] == overlay["name"] == "job-watch"
    assert root["version"] == overlay["version"] == "0.3.2"
    assert root["repository"] == overlay["repository"] == "https://github.com/J030104/Job-Watch-Plugin"
    meta = root["extensions"]["com.openai"]
    assert meta["interface"] == overlay["interface"]
    assert meta["onboardingSkill"] == overlay["onboardingSkill"] == "./skills/job-watch/SKILL.md"
    interface = meta["interface"]
    assert len(interface["displayName"]) <= 30
    assert 0 < len(interface["shortDescription"]) <= 30
    assert 0 < len(interface["longDescription"]) <= 4000
    assert all(isinstance(p, str) and 0 < len(p) <= 128 and "\n" not in p
               for p in interface["defaultPrompt"])
    assert len({" ".join(p.split()) for p in interface["defaultPrompt"]}) == len(interface["defaultPrompt"])
    assert interface["category"] == "Productivity"
    assert not (PLUGIN / ".app.json").exists()
    assert not (PLUGIN / "mcp.json").exists()
    assert not root.get("apps") and not meta.get("apps") and not overlay.get("apps")
    assert "author" not in root and "author" not in overlay
    for key in ["logo", "composerIcon", "logoDark", "composerIconDark"]:
        if key in interface:
            target = (PLUGIN / interface[key]).resolve()
            assert target.is_relative_to(PLUGIN) and target.is_file(), key
    skill = PLUGIN / "skills/job-watch/SKILL.md"
    assert skill.read_text().startswith("---\nname: job-watch\ndescription:")
    assert skill.stat().st_size <= 1024 * 1024

    problems = []
    count = 0
    secret = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})\b")
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    account_id = re.compile(r"\b(?:pluginrel_|plugins_|appgprj_|asdk_app_|connector_)[a-f0-9]{20,}\b")
    uuid = re.compile(r"\b[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\b", re.I)
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT)
        if any(part in {".git", "__pycache__", ".venv", "dist"} for part in relative.parts):
            continue
        if path.is_symlink():
            problems.append(str(relative) + ": symlink")
            continue
        if not path.is_file():
            continue
        count += 1
        text = path.read_text(encoding="utf-8")
        for name, pattern in [("credential", secret), ("email address", email), ("account binding", account_id)]:
            if pattern.search(text):
                problems.append(str(relative) + ": " + name)
        if uuid.search(text) and relative.parts[0] != "tests":
            problems.append(str(relative) + ": UUID outside fictional tests")
        for url in re.findall(r'https?://[^\s<>"\)]+', text):
            try:
                host = (urlsplit(url).hostname or "").lower()
            except ValueError:
                host = ""  # Source code can contain URL regex character classes.
            if host.endswith(".notion.site") or ".notion.site" in url:
                problems.append(str(relative) + ": Notion page URL")
        if relative.parts[0] == "plugins" and any(prefix in text for prefix in ["/workspace/", "/Users/", "/home/"]):
            problems.append(str(relative) + ": machine-specific path")
        if path.suffix == ".py":
            ast.parse(text)
        if path.suffix == ".md" and relative.parts[0] == "plugins":
            for link in re.findall(r"\]\(([^)]+)\)", text):
                if ":" in link or link.startswith("#"):
                    continue
                target = (path.parent / link.split("#")[0]).resolve()
                if not target.is_relative_to(PLUGIN) or not target.exists():
                    problems.append(str(relative) + ": missing or escaping reference")
    if problems:
        raise ValueError("Publication audit failed:\n" + "\n".join(problems))
    print(json.dumps({"status": "passed", "audited_text_files": count,
                      "plugin": root["name"], "version": root["version"],
                      "marketplace": marketplace["name"],
                      "scope": "source/structure audit; no live destination workflow claimed"}, indent=2))


if __name__ == "__main__":
    try:
        check()
    except (AssertionError, ValueError) as error:
        print(str(error) or "Package assertion failed", file=sys.stderr)
        sys.exit(1)
