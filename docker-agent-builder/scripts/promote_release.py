#!/usr/bin/env python3
"""Promote a reviewed Docker Agent release baseline.

Fetches the target release's schema, commit, and binary digests, then updates
the pinned values across the skill's source files. Supports --dry-run to
preview changes without writing. Always reviews the output before committing.

This script handles mechanical pin updates only. It does NOT update
references/coverage.md, references/core-schema.json, or asset templates —
those require human review of the release notes and feature changes.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _sources as sources  # noqa: E402

ROOT = SCRIPT_DIR.parent
REPO_ROOT = ROOT.parent

# Files that get pin updates
SOURCES_PY = SCRIPT_DIR / "_sources.py"
CHECK_DRIFT_PY = SCRIPT_DIR / "check_drift.py"
CHECK_RELEASE_PY = ROOT / "tests" / "check_release.py"
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "docker-agent-builder.yml"
SOURCE_MANIFEST = ROOT / "references" / "source-manifest.md"
COVERAGE_MD = ROOT / "references" / "coverage.md"

LINUX_BINARY_URL_TEMPLATE = (
    "https://github.com/docker/docker-agent/releases/download/{tag}/docker-agent-linux-amd64"
)


def fetch_release_data(tag: str, timeout: float) -> dict:
    """Fetch all pinned values for a release tag."""
    result: dict = {"tag": tag}

    # Schema SHA-256
    schema_url = sources.schema_url(tag)
    schema_bytes = sources.fetch_bytes(schema_url, timeout)
    result["schema_sha256"] = sources.sha256_bytes(schema_bytes)
    result["schema_url"] = schema_url

    # Config version from schema
    schema_doc = json.loads(schema_bytes.decode("utf-8"))
    result["config_version"] = sources.schema_latest_version(schema_doc) or "unknown"

    # Commit SHA from git refs
    refs_url = f"{sources.REPO_API}/git/refs/tags/{tag}"
    refs_data = json.loads(sources.fetch_bytes(refs_url, timeout))
    result["commit_sha"] = refs_data["object"]["sha"]

    # Release metadata
    release_url = f"{sources.REPO_API}/releases/tags/{tag}"
    release_data = json.loads(sources.fetch_bytes(release_url, timeout))
    result["published_at"] = release_data.get("published_at", "unknown")
    result["release_url"] = release_data.get("html_url", "")
    result["release_notes"] = release_data.get("body", "")

    # Linux amd64 binary SHA-256 (large file — use extended limit)
    binary_url = LINUX_BINARY_URL_TEMPLATE.format(tag=tag)
    binary_bytes = sources.fetch_bytes(binary_url, timeout, max_bytes=200 * 1024 * 1024)
    result["linux_amd64_sha256"] = sources.sha256_bytes(binary_bytes)
    result["binary_url"] = binary_url

    # Current coverage.md hash (for MATRIX_SHA256)
    result["matrix_sha256"] = sources.sha256_bytes(COVERAGE_MD.read_bytes())

    return result


def read_current_pins() -> dict:
    """Read the currently pinned values from source files."""
    pins: dict = {}

    text = SOURCES_PY.read_text(encoding="utf-8")
    m = re.search(r'REVIEWED_RELEASE = "([^"]+)"', text)
    if m:
        pins["old_release"] = m.group(1)
    m = re.search(r'REVIEWED_SCHEMA_SHA256 = "([^"]+)"', text)
    if m:
        pins["old_schema_sha256"] = m.group(1)

    text = CHECK_DRIFT_PY.read_text(encoding="utf-8")
    m = re.search(r'REVIEWED_COMMIT = "([^"]+)"', text)
    if m:
        pins["old_commit_sha"] = m.group(1)
    m = re.search(r'MATRIX_SHA256 = "([^"]+)"', text)
    if m:
        pins["old_matrix_sha256"] = m.group(1)

    text = CHECK_RELEASE_PY.read_text(encoding="utf-8")
    m = re.search(r'LINUX_AMD64_SHA = "([^"]+)"', text)
    if m:
        pins["old_linux_amd64_sha256"] = m.group(1)

    return pins


def update_sources_py(content: str, data: dict, pins: dict) -> tuple[str, list[str]]:
    """Update _sources.py pins. Returns (new_content, changes)."""
    changes = []
    old_release = pins.get("old_release", "")
    old_schema = pins.get("old_schema_sha256", "")

    new_content = content.replace(
        f'REVIEWED_RELEASE = "{old_release}"',
        f'REVIEWED_RELEASE = "{data["tag"]}"',
    )
    if new_content != content:
        changes.append(f"  REVIEWED_RELEASE: {old_release} -> {data['tag']}")

    content = new_content
    new_content = content.replace(
        f'REVIEWED_SCHEMA_SHA256 = "{old_schema}"',
        f'REVIEWED_SCHEMA_SHA256 = "{data["schema_sha256"]}"',
    )
    if new_content != content:
        changes.append(f"  REVIEWED_SCHEMA_SHA256: {old_schema[:12]}... -> {data['schema_sha256'][:12]}...")

    return new_content, changes


def update_check_drift_py(content: str, data: dict, pins: dict) -> tuple[str, list[str]]:
    """Update check_drift.py pins. Returns (new_content, changes)."""
    changes = []
    old_commit = pins.get("old_commit_sha", "")
    old_matrix = pins.get("old_matrix_sha256", "")

    new_content = content.replace(
        f'REVIEWED_COMMIT = "{old_commit}"',
        f'REVIEWED_COMMIT = "{data["commit_sha"]}"',
    )
    if new_content != content:
        changes.append(f"  REVIEWED_COMMIT: {old_commit[:12]}... -> {data['commit_sha'][:12]}...")

    content = new_content
    # MATRIX_SHA256 only changes if coverage.md was modified
    if data["matrix_sha256"] != old_matrix:
        new_content = content.replace(
            f'MATRIX_SHA256 = "{old_matrix}"',
            f'MATRIX_SHA256 = "{data["matrix_sha256"]}"',
        )
        if new_content != content:
            changes.append(f"  MATRIX_SHA256: {old_matrix[:12]}... -> {data['matrix_sha256'][:12]}...")

    return new_content, changes


def update_check_release_py(content: str, data: dict, pins: dict) -> tuple[str, list[str]]:
    """Update check_release.py pins. Returns (new_content, changes)."""
    changes = []
    old_binary = pins.get("old_linux_amd64_sha256", "")

    new_content = content.replace(
        f'LINUX_AMD64_SHA = "{old_binary}"',
        f'LINUX_AMD64_SHA = "{data["linux_amd64_sha256"]}"',
    )
    if new_content != content:
        changes.append(f"  LINUX_AMD64_SHA: {old_binary[:12]}... -> {data['linux_amd64_sha256'][:12]}...")

    return new_content, changes


def update_ci_workflow(content: str, data: dict, pins: dict) -> tuple[str, list[str]]:
    """Update CI workflow matrix ref. Returns (new_content, changes)."""
    changes = []
    old_release = pins.get("old_release", "")

    old_pattern = f"ref: [{old_release}, main]"
    new_pattern = f"ref: [{data['tag']}, main]"

    new_content = content.replace(old_pattern, new_pattern)
    if new_content != content:
        changes.append(f"  CI matrix ref: [{old_release}, main] -> [{data['tag']}, main]")

    return new_content, changes


def update_source_manifest(content: str, data: dict, pins: dict) -> tuple[str, list[str]]:
    """Update source-manifest.md release evidence. Returns (new_content, changes)."""
    changes = []
    old_release = pins.get("old_release", "")
    old_schema = pins.get("old_schema_sha256", "")
    old_commit = pins.get("old_commit_sha", "")
    old_binary = pins.get("old_linux_amd64_sha256", "")

    new_content = content
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    published_date = data.get("published_at", "unknown")[:10]

    # Replace version strings
    replacements = [
        (old_release, data["tag"]),
        (old_schema, data["schema_sha256"]),
        (old_commit, data["commit_sha"]),
        (old_binary, data["linux_amd64_sha256"]),
    ]

    for old, new in replacements:
        if old and old in new_content:
            new_content = new_content.replace(old, new)
            changes.append(f"  Replaced {old[:12]}... -> {new[:12]}...")

    # Update review date (first occurrence of "Review date YYYY-MM-DD")
    new_content = re.sub(
        r"Review date \d{4}-\d{2}-\d{2}",
        f"Review date {today}",
        new_content,
        count=1,
    )

    # Update published date references
    new_content = re.sub(
        r"published \d{4}-\d{2}-\d{2}",
        f"published {published_date}",
        new_content,
    )

    return new_content, changes


def promote(tag: str, timeout: float, dry_run: bool) -> dict:
    """Main promotion logic. Returns a report dict."""
    report: dict = {
        "status": "ok",
        "tag": tag,
        "dry_run": dry_run,
        "changes": [],
        "warnings": [],
        "files_updated": [],
    }

    # Fetch new release data
    try:
        data = fetch_release_data(tag, timeout)
    except (OSError, ValueError, KeyError) as exc:
        report["status"] = "error"
        report["error"] = str(exc)
        return report

    report["data"] = data

    # Read current pins
    pins = read_current_pins()
    report["pins"] = pins

    old_release = pins.get("old_release", "unknown")
    if old_release == tag:
        report["status"] = "noop"
        report["message"] = f"Already at {tag}"
        return report

    # Update each file
    updates = [
        (SOURCES_PY, update_sources_py),
        (CHECK_DRIFT_PY, update_check_drift_py),
        (CHECK_RELEASE_PY, update_check_release_py),
        (CI_WORKFLOW, update_ci_workflow),
        (SOURCE_MANIFEST, update_source_manifest),
    ]

    for file_path, update_fn in updates:
        if not file_path.exists():
            report["warnings"].append(f"File not found: {file_path}")
            continue

        content = file_path.read_text(encoding="utf-8")
        new_content, changes = update_fn(content, data, pins)

        if new_content != content:
            rel_path = file_path.relative_to(REPO_ROOT)
            report["files_updated"].append(str(rel_path))
            report["changes"].append(f"{rel_path}:")
            report["changes"].extend(changes)

            if not dry_run:
                file_path.write_text(new_content, encoding="utf-8")

    # Warnings about what was NOT updated
    report["warnings"].extend([
        "references/coverage.md was NOT updated — review new features and update matrix rows manually.",
        "references/core-schema.json was NOT updated — review if diagnostic subset needs new fields.",
        "assets/templates/*.yaml were NOT updated — review if templates need changes for new schema fields.",
        "Review the release notes and diff affected sources before merging.",
    ])

    return report


def generate_pr_body(report: dict) -> str:
    """Generate a markdown PR body from a promotion report."""
    data = report.get("data", {})
    pins = report.get("pins", {})
    old = pins.get("old_release", "?")
    tag = data.get("tag", "?")

    changes = "\n".join("- " + c for c in report.get("changes", []))
    warnings = "\n".join("- " + w for w in report.get("warnings", []))

    return f"""## Auto-promotion: {old} → {tag}

This PR was auto-generated when the weekly drift check detected a new stable release.

### Mechanical changes applied
{changes}

### New release data
| Field | Value |
|---|---|
| Tag | {tag} |
| Schema SHA-256 | `{data.get('schema_sha256', '?')}` |
| Commit | `{data.get('commit_sha', '?')}` |
| Linux amd64 SHA-256 | `{data.get('linux_amd64_sha256', '?')}` |
| Config version | {data.get('config_version', '?')} |
| Published | {data.get('published_at', '?')} |

### Manual review required before merging
- [ ] Review [release notes]({data.get('release_url', '')})
- [ ] Diff affected sources: [compare](https://github.com/docker/docker-agent/compare/{old}...{tag})
- [ ] Update `references/coverage.md` for new features
- [ ] Review `references/core-schema.json` diagnostic subset
- [ ] Review `assets/templates/` for needed changes
- [ ] Run `python3 -m unittest discover -s tests -v` locally
- [ ] Run `python3 scripts/check_drift.py --schema-ref {tag}` to verify clean

### Warnings
{warnings}
"""


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--schema-ref",
        type=sources.schema_selector,
        default="latest",
        help="Target release tag vX.Y.Z or 'latest' (default: %(default)s)",
    )
    parser.add_argument("--timeout", type=float, default=30.0, help="Download timeout in seconds")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing files")
    parser.add_argument("--json", action="store_true", help="Output JSON report")
    parser.add_argument("--pr-body", action="store_true", help="Output markdown PR body instead of JSON")
    parser.add_argument("--pr-body-from", type=Path, help="Read JSON report from file and output PR body")
    args = parser.parse_args(argv)

    # Handle --pr-body-from: read saved JSON report and generate PR body
    if args.pr_body_from:
        try:
            report = json.loads(args.pr_body_from.read_text(encoding="utf-8"))
            print(generate_pr_body(report))
            return 0
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Error reading report: {exc}", file=sys.stderr)
            return 2

    try:
        tag = sources.resolve_ref(args.schema_ref, args.timeout)
    except (OSError, ValueError) as exc:
        report = {"status": "error", "error": str(exc)}
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2

    report = promote(tag, args.timeout, args.dry_run)

    if args.pr_body:
        print(generate_pr_body(report))
    elif args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        status = report["status"]
        if status == "error":
            print(f"Error: {report.get('error', 'unknown')}", file=sys.stderr)
            return 2
        if status == "noop":
            print(report.get("message", "No changes needed"))
            return 0

        prefix = "[DRY RUN] " if args.dry_run else ""
        old_release = report.get("pins", {}).get("old_release", "?")
        print(f"{prefix}Promoting {old_release} -> {tag}")
        print()
        for change in report["changes"]:
            print(change)
        print()
        for warning in report["warnings"]:
            print(f"Warning: {warning}")

        if args.dry_run:
            print()
            print("Run without --dry-run to apply changes.")

    return 0 if report["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
