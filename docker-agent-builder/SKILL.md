---
name: docker-agent-builder
description: Create, edit, migrate, repair, review or validate Docker Agent YAML and diagnose startup errors. Use for agent design, model selection, team routing, tools, MCP, RAG, hooks, permissions, packaging and runtime integrations tied to Docker Agent.
license: MIT
---

# Docker Agent Builder

Start with the user's target Docker Agent version and the smallest applicable example. Keep the requested provider, behavior, permissions, comments and configuration version unless a change is part of the task. Explain changes and unresolved limits. Never put secrets in YAML or reports.

## Choose a target

1. Honor an explicit `--schema-ref vX.Y.Z`. Otherwise use `--schema-ref installed` for a trusted local CLI or `--schema-ref latest` for [latest stable](https://github.com/docker/docker-agent/releases/latest). Reserve `--schema-ref main` for explicit preview requests. Omitting the selector keeps the [reviewed pin](references/source-manifest.md).
2. Run `python3 <skill-dir>/scripts/validate_agent_yaml.py --schema-info` with that selector. Repeat the resolved tag on every command below. For latest or unreviewed targets, run `python3 <skill-dir>/scripts/check_drift.py` with the selected ref and reconcile [Docker Docs](https://docs.docker.com/ai/docker-agent/) with [feature coverage](references/coverage.md). Report unavailable sources and unreviewed features. Never assume compatibility or fall back to main. Use the target config version for new YAML.
3. Follow [the authoring guide](references/authoring-guide.md) for field placement, reusable definitions and secret handling. Read [advanced configurations](references/advanced.md) for provider choices, context, delegation, evals, hooks, skills, MCP or hybrid retrieval. Read [runtime and distribution](references/runtime.md) for CLI modes, HCL boundaries, sandboxing, sessions, servers, SDKs and OCI. Keep user settings, CLI flags and agent fields separate.
4. Choose a file under `assets/templates/`. Adapt only needed sections. Keep external effects disabled during inspection. Never guess a key or silently replace a feature when release, schema and runtime disagree.

## Validate through the saved file

Install `scripts/requirements.txt` in a virtual environment. Commands use `python3` (`py -3` on Windows). Use `--offline` with a populated cache. See [the validation contract](references/validation-contract.md) for exit codes and limitations.

**Create, edit, migrate or repair** an authorized file and recheck after fixing errors. Compare before and after a migration.

```bash
python3 <skill-dir>/scripts/validate_agent_yaml.py <agent-file.yaml> --fix --schema-mode official --docker-check off
```

**Review or diagnose** without editing or invoking the runtime.

```bash
python3 <skill-dir>/scripts/validate_agent_yaml.py <agent-file.yaml> --schema-mode official --docker-check off --allow-legacy-version --json
```

Report findings by priority, YAML path, impact and verification criterion. For trusted, isolated inputs only, verify the selected CLI separately. A dry-run initializes configuration and can start dependencies. Treat it as execution. Check version, working directory, hooks, external references and sandbox defaults first.

```bash
python3 <skill-dir>/scripts/validate_agent_yaml.py <agent-file.yaml> --schema-mode official --docker-check required --runtime-env-policy error
```

Report target tag, coverage status, schema digest, config version, findings, dry-run status, explicit environment references and provider prerequisites by name. Require a trusted official-schema pass for a validity claim and a matching CLI pass for initialization. Disclose missing credentials, skipped checks and schema conflicts. A dry-run cannot prove inference, tool behavior or deployment.

## Resource map

- `references/coverage.md`, `references/authoring-guide.md`, `references/advanced.md` and `references/runtime.md` guide feature choices.
- `references/source-manifest.md`, `references/validation-contract.md`, `references/reviewed-refs.txt` and `scripts/refresh_official_sources.py` and `scripts/check_drift.py` govern source selection and checks. `references/core-schema.json` is diagnostic only.
- `assets/templates/` includes local synthetic fixtures. `references/upstream-mcp-definitions.yaml` is a static-only adaptation. See `references/THIRD_PARTY_NOTICES.md` and `references/docker-agent-LICENSE.txt`.
- `scripts/validate_agent_yaml.py` is the YAML entry point. Run `tests/test_validator.py` and `tests/test_versions.py` offline and `tests/check_release.py` with the reviewed schema as described in README.md.
