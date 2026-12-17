#!/usr/bin/env python3
"""Check an offline release cache, optionally adding source, docs and CLI checks."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import _sources as sources  # noqa: E402
import validate_agent_yaml as validator  # noqa: E402
from check_drift import DOCS, ArticleLinks, matrix_articles  # noqa: E402

TAG = sources.REVIEWED_RELEASE
SCHEMA_SHA = sources.REVIEWED_SCHEMA_SHA256
LINUX_AMD64_SHA = "f59be52becdf5c760a4b690a74bdfc755e9a23c54f69c45740e090f68c7d3969"
MATRIX = (ROOT / "references/coverage.md").read_text(encoding="utf-8")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(message)


def same_names(label: str, expected: set[str], actual: set[str]) -> None:
    require(expected == actual, f"{label} missing {expected-actual}, extra {actual-expected}")
    print(f"{label} matched ({len(expected)})")


def inventory(cache: Path, repo: Path | None, index: Path | None) -> None:
    info = validator.load_schema(mode="official", cache_dir=cache, schema_path=None,
                                 offline=True, refresh=False, timeout=1, schema_ref=TAG)
    require(info.sha256 == SCHEMA_SHA, f"Unexpected reviewed schema digest {info.sha256}")
    print(f"{TAG} schema SHA-256 {info.sha256}")
    require(info.latest_version == validator.BUNDLED_SNAPSHOT_VERSION, "Config version drift")
    same_names("Top-level fields", set(info.schema["properties"]), set(validator.TOP_LEVEL_ORDER))
    for section, order in (("AgentConfig", validator.AGENT_ORDER), ("ModelConfig", validator.MODEL_ORDER),
                           ("ProviderConfig", validator.PROVIDER_ORDER), ("Toolset", validator.TOOLSET_ORDER)):
        same_names(section, set(info.schema["definitions"][section]["properties"]), set(order))
    same_names("Toolset enum", validator.schema_toolset_types(info.schema)[0], validator.TOOLSET_TYPES)
    articles = matrix_articles(MATRIX)
    if index:
        links = ArticleLinks()
        links.feed(index.read_text(encoding="utf-8"))
        same_names("Stable article links", links.urls, articles)
    if repo:
        require((repo / "agent-schema.json").read_bytes() == (cache / sources.SCHEMA_FILENAME).read_bytes(),
                "The archive and cache schemas disagree")
        catalog = repo / "pkg/model/provider/catalog/providers.json"
        ids = {p["name"] for p in json.loads(catalog.read_text(encoding="utf-8"))}
        same_names("Canonical providers", ids, validator.BUILTIN_PROVIDERS)
        provider_rows = MATRIX.split("## Providers", 1)[1].split("## Tools", 1)[0]
        for name in ids:
            require(bool(re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", provider_rows)),
                    f"Missing provider in matrix: {name}")
        tag_root = f"https://github.com/docker/docker-agent/blob/{TAG}/"
        paths = {f"docs/{url[len(DOCS):]}index.md" for url in articles}
        paths.update(re.findall(re.escape(tag_root) + r"([^) ]+)", MATRIX))
        for path in sorted(paths):
            require((repo / path).is_file(), f"Missing tagged source for {path}")
        print(f"Tagged source paths verified ({len(paths)})")


def cli_setup(plugin: Path, home: Path, run) -> None:
    digest = hashlib.sha256()
    with plugin.open("rb") as binary:
        for chunk in iter(lambda: binary.read(1 << 20), b""):
            digest.update(chunk)
    require(digest.hexdigest() == LINUX_AMD64_SHA, "Expected reviewed Linux amd64 release binary")
    plugins = home / ".docker/cli-plugins"
    plugins.mkdir(parents=True)
    (plugins / "docker-agent").symlink_to(plugin.resolve())
    require(TAG in run("version"), "Wrong CLI version")
    same_names("CLI toolsets", validator.TOOLSET_TYPES,
               {line.split()[0] for line in run("toolsets").splitlines()[1:] if line.strip()})
    for sub in ("run", "serve", "share push", "share pull", "eval", "debug config", "sessions",
                "plans", "board", "doctor", "serve ag-ui", "serve mcp", "serve acp",
                "serve a2a", "serve api", "serve chat"):
        run(*sub.split(), "--help")
    print("CLI version and help verified")


def check_files(cache: Path, plugin: Path | None, work: Path) -> None:
    # No inherited credentials, real home, user settings or external CLI plugins.
    home = work / "home"
    home.mkdir()
    env = {"HOME": str(home), "PATH": os.defpath, "TELEMETRY_ENABLED": "false",
           "DOCKER_AGENT_AUTO_INSTALL": "false", "DOCKER_AGENT_AUTO_UPDATE": "false",
           "DOCKER_AGENT_HIDE_TELEMETRY_BANNER": "1", "DOCKER_AGENT_NO_TOKEN_EXCHANGE": "1"}
    docker = shutil.which("docker", path=os.defpath)

    def cli(*args: str) -> str:
        require(bool(docker), "docker CLI is needed for --plugin")
        return subprocess.check_output([docker, "agent", *args], cwd=work, env=env, text=True, timeout=30)

    def validate(file: Path, dry: bool = False, conflict: str = "") -> None:
        args = [sys.executable, str(ROOT / "scripts/validate_agent_yaml.py"), str(file),
                "--schema-mode", "official", "--offline", "--cache-dir", str(cache),
                "--docker-check", "required" if dry else "off", "--runtime-env-policy", "error", "--json"]
        result = subprocess.run(args, cwd=work, env=env, text=True, capture_output=True, timeout=45)
        require(result.returncode == (1 if conflict else 0), f"{file.name}: {result.stdout} {result.stderr}")
        report = json.loads(result.stdout)
        require(report["validation_level"] == "official", "Untrusted or non-official schema")
        if conflict:
            require(any(i["code"] == conflict for i in report["issues"]), f"Expected {conflict}")
        elif dry:
            require(report["docker"]["status"] == "passed", f"Dry-run failed for {file.name}")
            print(f"CLI initialization passed for {file.name}")

    if plugin:
        cli_setup(plugin, home, cli)
    templates = ROOT / "assets/templates"
    shutil.copytree(templates / "docs", work / "docs")
    files = sorted(templates.glob("*.yaml")) + [ROOT / "references/upstream-mcp-definitions.yaml"]
    local = {"local-controls", "local-team", "local-knowledge", "model-selection"}
    for source in files:
        dest = work / source.name
        shutil.copyfile(source, dest)
        validate(dest, dry=bool(plugin) and source.stem in local)
    print(f"Static YAML checks passed ({len(files)})")
    for kind, code in (("environment", "toolset-schema-conflict"), ("session_plan", "unknown-tool-type")):
        file = work / f"{kind}.yaml"
        file.write_text(f'{validator.OFFICIAL_SCHEMA_COMMENT}\n\nversion: "16"\n\nagents:\n'
                        '  root:\n    model: ollama/fixture\n    description: Synthetic fixture\n'
                        f'    toolsets:\n      - type: {kind}\n', encoding="utf-8")
        validate(file, conflict=code)
        if plugin:
            cli("run", f"./{file.name}", "--dry-run")
            tools = json.loads(cli("debug", "toolsets", f"./{file.name}", "--json"))[0]["tools"]
            expected = {"get_environment_info"} if kind == "environment" else set()
            same_names(f"{kind} runtime tools", expected, {t["name"] for t in tools})
    if plugin:
        file = "./local-controls.yaml"

        def resolved(*variants):
            flags = [part for name in variants for part in ("--flavor", name)]
            text = cli("debug", "config", file, *flags)
            cli("run", file, *flags, "--dry-run")
            return validator.parse_yaml(text, file)["agents"]["root"]

        base = resolved()
        one, two = "Return one sentence.", "Include both totals."
        require(one not in base["instruction"] and two not in base["instruction"], "Unexpected base patch")
        for order, expected, welcome in (
            (("concise", "detailed"), [one, two], "Totals first"),
            (("detailed", "concise"), [two, one], "Short answer"),
        ):
            agent = resolved(*order)
            lines = [line for line in agent["instruction"].splitlines() if line.strip()]
            original = [line for line in base["instruction"].splitlines() if line.strip()]
            require(lines == original + expected and agent["welcome_message"] == welcome,
                    f"Unexpected resolved configuration for {order}")
            print(f"Flavor order {order} passed (instruction sequence and welcome_message)")
        shutil.copyfile(templates / "local.hcl", work / "local.hcl")
        require("type: calculator" in cli("debug", "config", "./local.hcl"), "HCL tool missing")
        cli("run", "./local.hcl", "--dry-run")
        print("HCL CLI initialization passed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=sources.cache_for(TAG))
    parser.add_argument("--source-dir", type=Path, help="Extracted reviewed Docker Agent tag")
    parser.add_argument("--docs-index", type=Path, help="Saved Docker Agent stable index HTML")
    parser.add_argument("--plugin", type=Path, help="Opt in to local Linux amd64 CLI checks using this binary")
    args = parser.parse_args()
    cache = args.cache_dir.resolve()
    inventory(cache, args.source_dir, args.docs_index)
    with tempfile.TemporaryDirectory() as directory:
        check_files(cache, args.plugin, Path(directory))


if __name__ == "__main__":
    main()
