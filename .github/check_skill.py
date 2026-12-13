"""Check one skill from its directory. Only invoke CLI help, never run examples."""

import re
import shlex
import subprocess
import sys
from functools import cache
from pathlib import Path

from ruamel.yaml import YAML


@cache
def options(script, command=""):
    args = [sys.executable, script]
    if command:
        args.append(command)
    help_text = subprocess.check_output([*args, "--help"], text=True, timeout=30)
    return set(re.findall(r"--[a-z][a-z0-9-]*", help_text))


def check_flags(script, command, flags):
    missing = set(flags) - options(script, command)
    if missing:
        raise SystemExit(f"{script} {command} has no options {sorted(missing)}")


def check_skill():
    text = Path("SKILL.md").read_text(encoding="utf-8")
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        raise SystemExit("SKILL.md must start with YAML front matter")
    yaml = YAML(typ="safe")
    metadata = yaml.load(text.split("---\n", 2)[1])
    if metadata.get("name") != Path.cwd().name:
        raise SystemExit("SKILL.md name must match the skill directory")
    agent = yaml.load(Path("agents/openai.yaml").read_text(encoding="utf-8"))
    for data, key in [(metadata, "description"), (agent["interface"], "display_name"),
                      (agent["interface"], "short_description")]:
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise SystemExit(f"Missing or invalid {key}")

    for path in re.findall(r"(?:`|\()(?:<skill-dir>/)?((?:scripts|references|assets|tests)/[\w./-]+)", text):
        if not Path(path).exists():
            raise SystemExit(f"Missing skill resource: {path}")

    examples = text.replace("\\\n", " ").replace("<skill-dir>/", "")
    for line in re.findall(r"^\s*python3 (scripts/.*)$", examples, re.MULTILINE):
        script, *args = shlex.split(line)
        command = args[0] if script == "scripts/llms_toolkit.py" else ""
        check_flags(script, command, [arg.split("=")[0] for arg in args if arg.startswith("--")])

    if metadata["name"] == "m42sd-skill":
        for names, details in re.findall(r"^\| (`[^|]+) \| (.*)$", text, re.MULTILINE):
            for command in re.findall(r"`([a-z-]+)`", names):
                check_flags("scripts/m42.py", command, re.findall(r"--[a-z-]+", details))
        for command in ("add-comment", "delete-journal", "update-ticket",
                        "forward-ticket", "close-ticket", "reopen-ticket"):
            check_flags("scripts/m42.py", command, ["--expected-timestamp"])


if __name__ == "__main__":
    check_skill()
