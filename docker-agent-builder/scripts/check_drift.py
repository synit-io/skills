#!/usr/bin/env python3
"""Read-only upstream comparison. Never update pins, caches or the coverage matrix."""

from __future__ import annotations

import argparse
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import _sources as sources
from refresh_official_sources import validate_schema

DOCS = "https://docs.docker.com/ai/docker-agent/"
MATRIX = Path(__file__).resolve().parents[1] / "references/coverage.md"
MATRIX_SHA256 = "4a080a826b3de0270fd60c82d3bd02cf636e3c777aca5ceff9707d3c6e4e7770"
REVIEWED_COMMIT = "f8d136f584cb2aceae24624e4ebc904b985774f8"
PROVIDERS = "pkg/model/provider/catalog/providers.json"


class ArticleLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: set[str] = set()

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href") or ""
        if href.startswith("/ai/docker-agent/"):
            href = "https://docs.docker.com" + href
        if href.startswith(DOCS) and href != DOCS and href.endswith("/"):
            self.urls.add(href)


def matrix_articles(text: str) -> set[str]:
    return set(re.findall(re.escape(DOCS) + r"[^) ]+/", text))


def relevant(path: str) -> bool:
    if path.startswith(("cmd/", "pkg/config/latest/")):
        return path.endswith(".go") and not path.endswith("_test.go")
    return path == PROVIDERS or (path.startswith("docs/") and path.endswith(".md"))


def tree(ref: str, timeout: float) -> tuple[str, dict[str, str]]:
    url = f"{sources.REPO_API}/git/trees/{sources.schema_ref(ref)}?recursive=1"
    data = json.loads(sources.fetch_bytes(url, timeout))
    if (not isinstance(data, dict) or data.get("truncated") is not False
            or not isinstance(data.get("tree"), list)
            or not re.fullmatch("[0-9a-f]{40}", str(data.get("sha", "")))):
        raise ValueError(f"Incomplete Git tree for {ref} at {url}")
    files = {}
    for entry in data["tree"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ValueError(f"Malformed Git tree for {ref}")
        if entry.get("type") == "blob" and relevant(entry["path"]):
            if not re.fullmatch("[0-9a-f]{40}", str(entry.get("sha", ""))):
                raise ValueError(f"Missing blob ID for {ref} {entry['path']}")
            files[entry["path"]] = entry["sha"]
    if not any(p.startswith("cmd/") for p in files) or not any(p.startswith("docs/") for p in files):
        raise ValueError(f"Missing CLI or documentation sources for {ref}")
    return data["sha"], files


def schema(ref: str, timeout: float) -> tuple[dict, str, str]:
    raw = sources.fetch_bytes(sources.schema_url(ref), timeout)
    doc, version = validate_schema(raw)
    if not version:
        raise ValueError(f"Cannot identify configuration version for {ref}")
    return doc, version, sources.sha256_bytes(raw)


def changes(before: dict, after: dict, *, nested: bool = False) -> dict[str, list[str]]:
    """List changed paths. Expose removed enum and required values even within arrays."""
    result = {"added": [], "removed": [], "changed": []}

    def compare(left, right, path):
        if left == right:
            return
        if isinstance(left, dict) and isinstance(right, dict):
            for key in sorted(left.keys() | right.keys()):
                name = f"{path}.{key}" if path else key
                if key not in left:
                    result["added"].append(name)
                elif key not in right:
                    result["removed"].append(name)
                elif left[key] != right[key]:
                    if nested:
                        compare(left[key], right[key], name)
                    else:
                        result["changed"].append(name)
        elif isinstance(left, list) and isinstance(right, list):
            if path.endswith((".enum", ".required")):
                for label, values, other in (("added", right, left), ("removed", left, right)):
                    result[label].extend(f"{path}={json.dumps(v)}" for v in values if v not in other)
            else:
                compare(dict(enumerate(left)), dict(enumerate(right)), path)
        else:
            result["changed"].append(path)

    compare(before, after, "")
    return {key: values for key, values in result.items() if values}


def check(selector: str, timeout: float) -> dict:
    tag = sources.REVIEWED_RELEASE
    ref = sources.resolve_ref(selector, timeout)
    before, old_config, old_digest = schema(tag, timeout)
    commit, files = tree(tag, timeout)
    if old_digest != sources.REVIEWED_SCHEMA_SHA256 or commit != REVIEWED_COMMIT:
        raise ValueError(f"Reviewed {tag} no longer matches its pinned schema or commit. Investigate upstream.")
    if ref == tag:
        after, config, digest = before, old_config, old_digest
        new_commit, new_files = commit, files
    else:
        after, config, digest = schema(ref, timeout)
        new_commit, new_files = tree(ref, timeout)

    matrix = MATRIX.read_text(encoding="utf-8")
    matrix_digest = sources.sha256_bytes(matrix.encode())
    links = ArticleLinks()
    links.feed(sources.fetch_bytes(DOCS, timeout).decode())
    if not links.urls or not matrix_articles(matrix):
        raise ValueError("Cannot read stable article inventory or local feature matrix")
    articles = changes(dict.fromkeys(matrix_articles(matrix)), dict.fromkeys(links.urls))
    changed_paths = changes(files, new_files)
    warnings = []
    warning = sources.coverage_warning(ref, digest)
    if warning:
        warnings.append(warning)
    if old_digest != digest:
        warnings.append("Schema bytes changed. Review fields, constraints and config versions.")
    if changed_paths:
        warnings.append("Review tagged CLI, loader, provider or documentation changes against the matrix.")
    if articles:
        warnings.append("Stable navigation differs from the matrix. Check added and removed links.")
    if matrix_digest != MATRIX_SHA256:
        warnings.append("Feature matrix changed since review. Recheck evidence, statuses and examples.")
    return {
        "status": "review" if warnings else "clean", "warnings": warnings,
        "baseline": tag, "requested_ref": selector, "schema_ref": ref, "commit": new_commit,
        "coverage": "preview" if ref == "main" else ("unreviewed" if warnings else "reviewed"),
        "schema_sha256": digest,
        "baseline_config": old_config, "config": config, "schema": changes(before, after, nested=True),
        "source_paths": changed_paths, "tracked_files": len(new_files),
        "matrix_sha256": matrix_digest, "stable_articles": len(links.urls), "articles": articles,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema-ref", type=sources.schema_selector, default="latest",
                        help="Compare latest (default), installed, vX.Y.Z or main preview")
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = check(args.schema_ref, args.timeout)
    except (OSError, ValueError) as exc:
        report = {"status": "incomplete", "requested_ref": args.schema_ref,
                  "warnings": [f"Cannot establish upstream coverage: {exc}"]}
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"Docker Agent drift: {report['status']} ({args.schema_ref})")
        if "schema_ref" in report:
            print(f"{report['baseline']} -> {report['schema_ref']} ({report['commit']})")
            print(f"Configuration {report['baseline_config']} -> {report['config']}")
            for section in ("schema", "source_paths", "articles"):
                for kind, items in report[section].items():
                    print(f"{section} {kind}: {', '.join(items)}")
        for warning in report["warnings"]:
            print(f"Warning: {warning}")
    return {"clean": 0, "review": 1, "incomplete": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
