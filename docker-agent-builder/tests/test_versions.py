#!/usr/bin/env python3
"""Synthetic version selection, cache protection and release-drift regressions."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import _sources as sources  # noqa: E402
import check_drift as drift  # noqa: E402
import refresh_official_sources as refresh  # noqa: E402
import validate_agent_yaml as validator  # noqa: E402

TAG = sources.REVIEWED_RELEASE
PATCH = "v1.171.1"  # Synthetic candidate, never fetched.
SCHEMA = {
    "title": "Docker Agent Configuration", "description": "Docker Agent fixture",
    "properties": {"version": {"enum": ["15", "16"]}},
    "definitions": {"Example": {"properties": {"old": {}, "mode": {"enum": ["old", "kept"]}}}},
}
YAML = '''version: "15"
agents:
  root:
    model: ollama/fixture
    description: Synthetic example
'''


def encoded(value):
    return json.dumps(value).encode()


def release(tag, **overrides):
    return encoded(dict({"tag_name": tag, "draft": False, "prerelease": False,
                         "html_url": f"https://github.com/docker/docker-agent/releases/tag/{tag}"}, **overrides))


def invoke(module, *args):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = module.main([*args, "--json"])
    return code, json.loads(out.getvalue())


class VersionTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.cache = self.root / "cache"
        self.path = self.root / "fixture.yaml"
        self.path.write_text(YAML, encoding="utf-8")
        self.enter_patch(sources, "DEFAULT_CACHE_DIR", self.cache)
        self.enter_patch(sources, "REVIEWED_SCHEMA_SHA256", sources.sha256_bytes(encoded(SCHEMA)))
        self.fetch = self.enter_patch(sources, "fetch_bytes", side_effect=self.download)
        self.urls = {sources.LATEST_URL: release(PATCH)}
        self.urls.update({sources.schema_url(ref): encoded(SCHEMA) for ref in (TAG, PATCH, "main")})

    def enter_patch(self, obj, attribute, *args, **kwargs):
        patch = mock.patch.object(obj, attribute, *args, **kwargs)
        self.addCleanup(patch.stop)
        return patch.start()

    def download(self, url, timeout):
        value = self.urls[url]  # Any unplanned network call fails the test.
        if isinstance(value, Exception):
            raise value
        return value

    def test_default_pin_and_explicit_tag_skip_discovery(self):
        with mock.patch.object(sources, "probe_cli", side_effect=AssertionError):
            for args, ref in (([], TAG), (["--schema-ref", PATCH], PATCH)):
                code, info = invoke(validator, "--schema-info", *args)
                self.assertEqual((code, info["schema_ref"]), (0, ref))
                self.assertEqual(info["coverage"], "reviewed" if ref == TAG else "unreviewed")
        self.assertEqual([c.args[0] for c in self.fetch.call_args_list],
                         [sources.schema_url(TAG), sources.schema_url(PATCH)])

    def test_latest_refresh_and_installed_share_only_concrete_cache(self):
        code, result = invoke(refresh, "--schema-only", "--schema-ref", "latest")
        self.assertEqual((code, result["schema_ref"], result["coverage"]), (0, PATCH, "unreviewed"))
        self.assertTrue(result["notices"])
        self.fetch.reset_mock()
        with mock.patch.object(sources, "probe_cli", return_value=(["docker", "agent"], PATCH)):
            code, data = invoke(validator, "--schema-info", "--offline", "--schema-ref", "installed")
        self.assertEqual((code, data["requested_ref"], data["schema_ref"]), (0, "installed", PATCH))
        self.assertEqual(Path(data["source"]).parent, self.cache / PATCH)
        self.assertIn("unreviewed", data["warning"])
        for args in ([], ["--schema-ref", "main"], ["--schema-ref", "latest"]):
            self.assertEqual(invoke(validator, "--schema-info", "--offline", *args)[0], 2)
        self.fetch.assert_not_called()

    def test_latest_formats_to_resolved_pin_and_offline_review_preserves_values(self):
        opts = [str(self.path), "--docker-check", "off", "--allow-legacy-version"]
        code, result = invoke(validator, *opts, "--fix", "--schema-ref", "latest")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["schema"]["requested_ref"], "latest")
        self.assertIn("coverage-unreviewed", {i["code"] for i in result["issues"]})
        expected = f"# yaml-language-server: $schema={sources.schema_url(PATCH)}\n\n{YAML}"
        self.assertEqual(self.path.read_text(), expected)
        code, result = invoke(validator, *opts, "--offline", "--schema-ref", PATCH)
        self.assertEqual(code, 0, result)
        self.assertEqual(self.path.read_text(), expected)

    def test_missing_latest_or_schema_never_edits_or_uses_main(self):
        for key in (sources.LATEST_URL, sources.schema_url(PATCH)):
            with mock.patch.dict(self.urls, {key: OSError("network unavailable")}):
                code, result = invoke(validator, str(self.path), "--schema-ref", "latest",
                                      "--fix", "--docker-check", "off")
            self.assertEqual(code, 2)
            self.assertIn("network unavailable", result["error"])
            self.assertEqual(self.path.read_text(), YAML)
        self.assertNotIn(sources.schema_url("main"), [c.args[0] for c in self.fetch.call_args_list])

    def test_invalid_metadata_cannot_select_preview_or_nonrelease(self):
        for data in (release("main"), release(PATCH + "-rc1"), release(PATCH, prerelease=True),
                     release(PATCH, draft=True), release(PATCH, html_url=""), b"{}", b"null", b"bad"):
            self.urls[sources.LATEST_URL] = data
            self.assertEqual(invoke(validator, "--schema-info", "--schema-ref", "latest")[0], 2)

    def test_plugin_standalone_and_unrecognized_build(self):
        for executable, prefix in (("docker", "docker agent"), ("docker-agent", "docker-agent")):
            with mock.patch.object(sources.shutil, "which", side_effect=lambda n: n if n == executable else None):
                for version in (TAG, PATCH + "-rc.2", "dev", "main"):
                    process = subprocess.CompletedProcess([], 0, f"{prefix} version {version}\nCommit: abc\n")
                    with mock.patch.object(sources.subprocess, "run", return_value=process) as run:
                        if version == TAG:
                            self.assertEqual(sources.resolve_ref("installed", 2, offline=True), TAG)
                        else:
                            with self.assertRaises(ValueError):
                                sources.resolve_ref("installed", 2)
                        self.assertEqual(run.call_args.args[0], [*prefix.split(), "version"])
        with mock.patch.object(sources.shutil, "which", return_value=None):
            self.assertEqual(invoke(validator, "--schema-info", "--schema-ref", "installed")[0], 2)
        self.fetch.assert_not_called()

    def test_runtime_mismatch_is_reported_even_when_initialization_succeeds(self):
        run = subprocess.CompletedProcess([], 0, "fixture")
        with mock.patch.object(sources, "probe_cli", return_value=(["fake"], PATCH)), \
                mock.patch.object(validator.subprocess, "run", return_value=run):
            code, report = invoke(validator, str(self.path), "--fix", "--allow-legacy-version",
                                  "--docker-check", "required")
        self.assertEqual(code, 0, report)
        self.assertEqual(report["docker"]["cli_ref"], PATCH)
        self.assertIn("runtime-version-mismatch", {issue["code"] for issue in report["issues"]})

    def test_changed_bytes_at_reviewed_tag_preserve_cached_pin(self):
        self.assertEqual(invoke(refresh, "--schema-only")[0], 0)
        self.urls[sources.schema_url(TAG)] = encoded(dict(SCHEMA, extra="changed"))
        code, result = invoke(validator, "--schema-info", "--refresh-schema")
        self.assertEqual(code, 2)
        self.assertIn("Keeping reviewed cache", result["error"])
        with redirect_stderr(io.StringIO()):
            self.assertEqual(refresh.main(["--schema-only"]), 2)
        self.assertEqual(invoke(validator, "--schema-info", "--offline")[1]["coverage"], "reviewed")

    def test_preview_is_always_marked_even_with_identical_schema(self):
        code, data = invoke(validator, "--schema-info", "--schema-ref", "main")
        self.assertEqual((code, data["coverage"]), (0, "preview"))
        self.assertIn("preview", data["warning"])
        self.fetch.assert_called_once()


class DriftTests(unittest.TestCase):
    def setUp(self):
        self.matrix = f"[feature]({drift.DOCS}features/cli/)"
        self.files = {"cmd/root/run.go": "1", "docs/features/cli/index.md": "2", "docs/tools/old.md": "3"}
        self.urls = {sources.LATEST_URL: release(TAG), drift.DOCS: b'<a href="/ai/docker-agent/features/cli/">'}
        for ref in (TAG, PATCH, "main"):
            self.urls[sources.schema_url(ref)] = encoded(SCHEMA)
            self.urls[self.tree_url(ref)] = self.tree(self.files)
        for patch in (mock.patch.object(sources, "fetch_bytes", side_effect=self.download),
                      mock.patch.object(sources, "REVIEWED_SCHEMA_SHA256", sources.sha256_bytes(encoded(SCHEMA))),
                      mock.patch.object(drift, "MATRIX_SHA256", sources.sha256_bytes(self.matrix.encode())),
                      mock.patch.object(drift, "MATRIX", mock.Mock(read_text=mock.Mock(return_value=self.matrix))),
                      mock.patch.object(sources, "atomic_write", side_effect=AssertionError)):
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def tree_url(ref):
        return f"{sources.REPO_API}/git/trees/{ref}?recursive=1"

    @staticmethod
    def tree(files):
        return encoded({"truncated": False, "sha": drift.REVIEWED_COMMIT, "tree": [
            {"type": "blob", "path": path, "sha": value * 40} for path, value in files.items()
        ]})

    def download(self, url, timeout):
        data = self.urls[url]
        if isinstance(data, Exception):
            raise data
        return data

    def test_reviewed_baseline_is_clean(self):
        code, report = invoke(drift)
        self.assertEqual((code, report["status"], report["warnings"]), (0, "clean", []))

    def test_patch_with_unchanged_schema_and_cli_still_needs_review(self):
        self.urls[sources.LATEST_URL] = release(PATCH)
        code, report = invoke(drift)
        self.assertEqual((code, report["schema"], report["source_paths"]), (1, {}, {}))
        self.assertEqual(report["coverage"], "unreviewed")

    def test_added_removed_fields_enums_and_version(self):
        self.urls[sources.schema_url(PATCH)] = encoded(dict(
            SCHEMA, properties={"version": {"enum": ["16", "17"]}},
            definitions={"Example": {"properties": {"new": {}, "mode": {"enum": ["kept"]}}}}))
        code, report = invoke(drift, "--schema-ref", PATCH)
        self.assertEqual((code, report["config"]), (1, "17"))
        self.assertIn("definitions.Example.properties.new", report["schema"]["added"])
        self.assertIn("definitions.Example.properties.old", report["schema"]["removed"])
        self.assertIn('definitions.Example.properties.mode.enum="old"', report["schema"]["removed"])

    def test_preview_reports_cli_docs_and_catalog_changes(self):
        self.urls[self.tree_url("main")] = self.tree({
            "cmd/root/run.go": "4", "docs/features/cli/index.md": "5", drift.PROVIDERS: "6"})
        code, report = invoke(drift, "--schema-ref", "main")
        self.assertEqual((code, report["coverage"]), (1, "preview"))
        self.assertEqual(report["source_paths"], {"added": [drift.PROVIDERS], "removed": ["docs/tools/old.md"],
                                                   "changed": ["cmd/root/run.go", "docs/features/cli/index.md"]})

    def test_matrix_content_or_live_navigation_change_alone_requires_review(self):
        drift.MATRIX.read_text.return_value += " changed status"
        self.assertEqual(invoke(drift)[0], 1)
        drift.MATRIX.read_text.return_value = self.matrix
        self.urls[drift.DOCS] = b'<a href="/ai/docker-agent/new/">'
        code, report = invoke(drift)
        self.assertEqual(code, 1)
        self.assertEqual(report["articles"], {"added": [drift.DOCS + "new/"],
                                              "removed": [drift.DOCS + "features/cli/"]})

    def test_missing_sources_network_errors_and_moved_pin_are_incomplete(self):
        for url, body in ((sources.LATEST_URL, OSError("no network")), (drift.DOCS, b""),
                          (self.tree_url(TAG), b'{"truncated":true}'), (self.tree_url(TAG), b"null"),
                          (sources.schema_url(TAG), encoded(dict(SCHEMA, extra="changed"))),
                          (sources.schema_url(TAG), b"{}")):
            with self.subTest(url=url), mock.patch.dict(self.urls, {url: body}):
                code, report = invoke(drift)
                self.assertEqual((code, report["status"]), (2, "incomplete"))
                self.assertTrue(report["warnings"])


class MaintenanceTests(unittest.TestCase):
    def test_review_pins_and_matrix_hash(self):
        digest = sources.sha256_bytes(drift.MATRIX.read_text(encoding="utf-8").encode())
        self.assertEqual(digest, drift.MATRIX_SHA256)
        manifest = (ROOT / "references/source-manifest.md").read_text(encoding="utf-8")
        for pin in (TAG, sources.REVIEWED_SCHEMA_SHA256, drift.REVIEWED_COMMIT):
            self.assertIn(pin, manifest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
