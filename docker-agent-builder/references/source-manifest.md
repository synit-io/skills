# Source manifest

Review date 2026-12-17. [Docker Docs](https://docs.docker.com/) and [its index](https://docs.docker.com/llms.txt) point to the [stable Docker Agent site](https://docs.docker.com/ai/docker-agent/). The [coverage matrix](coverage.md) maps all 115 article links found there to their release counterparts, plus selected tagged additions.

## Release evidence and precedence

1. Select the user's target. For a new latest-stable request, check [the releases endpoint](https://api.github.com/repos/docker/docker-agent/releases/latest) and [release notes](https://github.com/docker/docker-agent/releases/latest). The reviewed stable release is [v1.171.0](https://github.com/docker/docker-agent/releases/tag/v1.171.0), published 2026-12-10, prerelease false. Linux amd64 executable SHA-256 `f59be52becdf5c760a4b690a74bdfc755e9a23c54f69c45740e090f68c7d3969`. Its version identifies commit [f8d136f584cb2aceae24624e4ebc904b985774f8](https://github.com/docker/docker-agent/commit/f8d136f584cb2aceae24624e4ebc904b985774f8).
2. The [tagged schema](https://raw.githubusercontent.com/docker/docker-agent/v1.171.0/agent-schema.json) has SHA-256 `04c80dbb3efd0d8da7af6c0b6ab7982f210250403d9020badc00c385e831abb8`, Draft 7, latest configuration version `"16"`. Its bytes match [the source archive](https://github.com/docker/docker-agent/archive/refs/tags/v1.171.0.tar.gz). The default official URL uses this tag. The schema's internal main-branch `$id` does not identify a release. Compare actual bytes, source metadata, `docker agent version` and CLI help.
3. Reconcile [tagged docs](https://github.com/docker/docker-agent/tree/v1.171.0/docs), [examples](https://github.com/docker/docker-agent/tree/v1.171.0/examples), [CLI reference](https://github.com/docker/docker-agent/blob/v1.171.0/docs/features/cli/index.md), [source validation](https://github.com/docker/docker-agent/blob/v1.171.0/pkg/config/latest/validate.go), [routing](https://github.com/docker/docker-agent/blob/v1.171.0/pkg/config/latest/routing.go), [evaluators](https://github.com/docker/docker-agent/blob/v1.171.0/pkg/config/latest/evaluators.go) and [provider catalog](https://github.com/docker/docker-agent/blob/v1.171.0/pkg/model/provider/catalog/providers.json). Keep schema failures visible even when the runtime accepts a field.
4. The [development site](https://docker.github.io/docker-agent/), [llms.txt](https://docker.github.io/docker-agent/llms.txt) and [main schema](https://raw.githubusercontent.com/docker/docker-agent/main/agent-schema.json) can be ahead. The preview schema sampled here (`e3396545099b8066b7674fadffc5f2e7acec3f25caced8da82ea4dcaf2c9ff72`) also says `"16"`. It adds harness effort enum values `none` and `minimal` and mentions additional providers and Google Decisions. These differences do not establish support in v1.171.0.
5. The bundled core schema, list of known providers, semantic checks and references describe the reviewed release. They cannot establish compatibility across releases. Confirm any discrepancies with that target's docs and loader.

## Selecting and updating the target

The validator and refresh script default to the reviewed release. The read-only drift check defaults to `latest`. All three accept the same `--schema-ref` selectors.

| Selection | Resolution and limits |
| --- | --- |
| `vX.Y.Z` | Use the exact tag, including older pins. Reuse its own trusted cache offline. Release existence alone cannot establish reviewed coverage. |
| `installed` | Run the local Docker plugin version probe, then try the standalone binary when the plugin is unavailable. Only use a trusted CLI. An ambiguous or prerelease version stops selection. This also works with `--offline` and a matching cached schema. |
| `latest` | Query [GitHub's official Docker Agent latest release endpoint](https://api.github.com/repos/docker/docker-agent/releases/latest). Require an exact release tag and matching release page, with draft and prerelease both false. An offline or failed lookup stops with exit 2. Retry with a known cached tag for offline work. |
| `main` | Opt in to the moving preview. Always report the schema digest and preview status. A matching config version alone says nothing about release compatibility. |

Use `python3 scripts/validate_agent_yaml.py --schema-info --schema-ref installed --json` or replace `installed` with `latest`. Pin the returned `schema_ref` for subsequent commands, including refresh. Dynamic selectors never enter schema URLs, editor directives or cache names. `--schema PATH` is a separate explicit snapshot. Use `--schema-only` when a development index is unnecessary. For no network and no CLI invocation, select a cached exact tag with `--offline --docker-check off`. A refresh refuses to replace a verified reviewed cache with changed bytes at the same tag.

## Release drift and maintenance

Run `python3 -B scripts/check_drift.py --json` on demand or via the read-only weekly/manual CI job. Repeat with `--schema-ref vX.Y.Z` to investigate a pin, or `--schema-ref main` for a deliberate preview. The check writes no cache, changes no baseline and executes no upstream code. Only `installed` invokes a local CLI version probe.

- **0** means the selected ref, schema bytes, Git commit, tracked source set, stable navigation and local matrix agree with the reviewed baseline. For a fixed ref this says nothing about newer releases.
- **1** requests human review for any other release (including a patch with identical schema), preview, schema or source change, article set mismatch or edited matrix. Inspect the reported field paths, removed enum values, Git paths and article URLs. Array indexes can shift, and documentation edits can be purely editorial.
- **2** means missing, inconsistent or unreadable evidence, including a changed baseline commit or digest, a truncated tree, rate limiting or a network failure. Record the gap, retry later or use existing pins offline. Never substitute main.

The [recursive source tree](https://api.github.com/repos/docker/docker-agent/git/trees/v1.171.0?recursive=1) supplies Git blob IDs for non-test Go sources below `cmd/` and `pkg/config/latest/`, the provider catalog and all Markdown under `docs/`. Compare the stable site's article URLs against [coverage.md](coverage.md). Its normalized LF text is also pinned by SHA-256. The check does not execute the new CLI, inspect every rendered page for in-place edits, discover every dependency change or infer feature semantics.

1. Save the comparison output outside the checkout. Review the release notes and diff each affected source against the old tag. Inspect new, removed and changed fields and commands, including defaults, pricing, deprecations, experiments and conflicts. Recheck stable articles and CLI help with the exact verified executable.
2. Refresh the candidate schema in a separate cache with `python3 scripts/refresh_official_sources.py --schema-only --schema-ref vX.Y.Z`. Retain old cache directories and exact tag directives. Test trusted synthetic files with that tag before changing the baseline.
3. Update the release evidence, matrix rows, affected guides, templates, diagnostic subset, names and regressions together. For a reviewed promotion change `REVIEWED_RELEASE` and `REVIEWED_SCHEMA_SHA256` in `_sources.py`, `REVIEWED_COMMIT` and `MATRIX_SHA256` in `check_drift.py`, the CLI hash in `tests/check_release.py` and the CI schema matrix. Verify digests independently before editing pins. Do not copy hashes from an unexamined drift report.
4. Run `python3 -m unittest discover -s tests -v`, the [release check](../README.md#reproduce-the-release-check) with archive, navigation and verified CLI, and the drift check again. Record what could not be exercised. A clean comparison never replaces feature review.

## Refresh policy

This section is the single definition of the cache refresh policy.

- The local cache lives in `~/.cache/docker-agent-builder/<tag>` for a release and `~/.cache/docker-agent-builder` for main (`--cache-dir` on both scripts specifies an exact directory, so choose different ones per target). Cache reads require the exact expected URL. Each cache holds `agent-schema.json`, `llms.txt`, and one `*.meta.json` record per file with `source`, `fetched_at`, `sha256`, `bytes`, and (for the schema) `latest_version`.
- The validator refreshes `agent-schema.json` on its own: it reuses the cache while the record is younger than `--max-age` hours (default 24), downloads otherwise, and falls back to the cache with a warning when the download fails. `--refresh-schema` forces a download; `--offline` forbids one.
- The development index `llms.txt` always tracks main, even in a tag cache. It is refreshed only by `scripts/refresh_official_sources.py`. When the index is needed, reuse it if fetched within 24 hours. Otherwise run the script with `--llms-only` if online. If it fails, use the existing cache. If no cache exists, work from the bundled authoring guide and disclose that current official documentation was unavailable.
- A refresh that yields a different digest than the previously cached copy prints a notice with both digests and versions (the validator reports it as an `info` finding).
- Release artifacts and the repository never contain these caches; each installation maintains its own. Do not replace official-source content with third-party summaries.

## Cache integrity

The digest in a `*.meta.json` record is the SHA-256 of the bytes that were downloaded, written by the same process next to the file. Comparing the file against it detects local corruption or accidental edits. It does not establish that the download was authentic: that trust comes from the verified TLS connection to the official URL at download time, and from the cache directory being under your control rather than shipped alongside the file being validated.

## Bundled snapshot inventory

- `references/upstream-mcp-definitions.yaml` — adapted reusable-MCP example, SHA-256 `bafe4a6974750c52f1b20d4cd3f687d8aaea7f05f91ed1d8d6b3b1d47998ee1e`. Modified from [the tagged example](https://github.com/docker/docker-agent/blob/v1.171.0/examples/mcp-definitions.yaml) for static validation only. The local server path is intentionally absent.
- `references/docker-agent-LICENSE.txt` — upstream Apache License 2.0 text, SHA-256 `58d1e17ffe5109a7ae296caafcadfdbe6a7d176f0bc4ab01e12a689b0499d8bd`.
- `references/core-schema.json` — skill-authored conservative diagnostic subset, SHA-256 `2a1ec0aa3c9e80ae8b5fd2aca7bfc5d2d847a88db7b1688c4258aa593e5b2951`; it is not an upstream or complete schema.

The official schema and `llms.txt` are fetched from Docker and stored only in the local cache (or in a directory named with `--vendor-dir`, which should be outside the repository). This keeps final validation tied to current upstream sources while retaining the bundled core schema as a clearly labeled offline diagnostic fallback.
