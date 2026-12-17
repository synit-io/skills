# Docker Agent authoring guide

## 1. Target and scope

Start with [Docker Agent](https://docs.docker.com/ai/docker-agent/), then use the [feature matrix](coverage.md), [target schema](source-manifest.md) and corresponding CLI. The skill validates YAML. HCL, slash commands, user settings, API requests and eval files have separate entry points.

## 2. Canonical document shape

This is a placement map in the formatter's section order, not a runnable file. Include only needed sections. The release schema requires a nonempty `agents` map. This skill additionally requires a quoted `version` and prohibits anchors for portability. Use `--schema-info` for the latest config version of the chosen release.

```yaml
# yaml-language-server: $schema=https://raw.githubusercontent.com/docker/docker-agent/v1.171.0/agent-schema.json
version: "16"
metadata: {}
providers: {}
models: {}
evaluators: {}
mcps: {}
rag: {}
commands: {}
skills: {}
toolsets: {}
permissions: {}
runtime: {}
budget: {}
budgets: {}
flavors: {}
agents: {}
```

Start from [minimal](../assets/templates/minimal.yaml) for a single model or [local controls](../assets/templates/local-controls.yaml) for a synthetic local fixture. No model named `fixture` is assumed to exist. Select an installed model before inference.

## 3. Agents and orchestration

Choose a descriptive `agents.<name>`, normally `root`. Set `model` or an external `harness`. A good `description` tells a coordinator when to delegate. Use `instruction` or `instruction_file` exclusively. Both accept one string or a list joined by blank lines. Instruction files must resolve to regular files beneath the local config directory. Inline required instructions for remote or OCI configurations.

Use `sub_agents` for delegated tasks that return, `handoffs` to transfer the active conversation or `force_handoff` for an unconditional next step. Use `routing` for hook-selected transitions. Verify local names, entry agent and cycles. External sub-agents support OCI, URL and named references. Prefer digest pins and inspect dependencies separately. See [agent controls](advanced.md#agent-controls).

## 4. Models and providers

An inline reference splits at the first slash, e.g. `ollama/fixture`. For reuse, specify `models.<id>.provider` and `models.<id>.model`, then use the ID on agents. A bare primary model can resolve through the catalog, but a typo may select an unintended model. Declare bare references in routing, fallback or compaction explicitly. The OpenAI examples preserve the repository's model choice. Check account access and API compatibility first.

Custom defaults belong in `providers`. This fragment needs environment values before use.

```yaml
providers:
  internal:
    provider: openai
    api_type: openai_chatcompletions
    base_url: "${env.INTERNAL_LLM_BASE_URL}"
    token_key: INTERNAL_LLM_API_KEY

models:
  internal-fast:
    provider: internal
    model: fixture
```

Use [model choices](advanced.md#model-choices) to distinguish credentials, routing and failover.

## 5. Toolsets

The reviewed release enum and CLI toolset types include:

```text
mcp, mcp_catalog, script, think, memory, filesystem, file, shell,
background_jobs, tasks, plan, calculator, random, datetime, environment,
session_context, todo, fetch, api, a2a, lsp, user_prompt, openapi, open_url,
model_picker, background_agents, scheduler, rag, git, webhook
```

`environment` is enumerated but rejected by the release schema's `anyOf`. See [conflicts](coverage.md#conflicts). `handoff` and `transfer_task` are generated from agent relationships.

- `mcp` needs exactly one of `ref`, `command` or `remote`. `lsp` needs `command`.
- `api` requires `api_config` and `webhook` requires `webhook_config`. `a2a`, `openapi` and `open_url` use `url`.
- `model_picker` requires `models`. `script` defines tools under `shell`. `rag` takes a local `ref` or inline `rag_config`.
- For `filesystem` or `file`, narrow `allow_list` and set `readonly: true` for inspection. Use a dedicated directory containing only intended inputs. `path` configures persistence for `tasks` and `memory`.

See [tool selection](advanced.md#tool-selection) for type-specific options.

## 6. Reuse

Share `models`, `mcps`, `rag` and `evaluators` by ID. Use `use_commands`, `use_skills`, `use_toolsets` and agent `budgets` to resolve top-level groups. A reusable toolset is a single mapping per name. Inline toolsets come first. Shared MCP/RAG references are resolved after this merge.

## 7. MCP and RAG

[Unix socket](../assets/templates/reusable-mcp.yaml) and [stdio](upstream-mcp-definitions.yaml) are static-only examples with deliberately absent local servers. A top-level MCP definition's own `ref` must be a `docker:` catalog reference. A toolset may instead point at a named definition. Limit exposed tools per agent.

Use [BM25](../assets/templates/local-knowledge.yaml) with the adjacent [synthetic notes](../assets/templates/docs/samples.md). RAG definitions place `docs` and `strategies` directly under the source name. See [retrieval](advanced.md#retrieval) for hybrid search and limits.

## 8. Commands and skills

Define shared groups at the top level and opt in per agent. [Commands and skills](advanced.md#commands-and-skills) explains client differences, discovery, inline definitions and fork scope. Docker Agent runtime skills are separate from this authoring skill.

## 9. Output, hooks and limits

Use agent `structured_output` with `name` and a JSON Schema object. For strict output include every property in `required` and decide `additionalProperties` deliberately. Compare [native](../assets/templates/structured-output.yaml) and [tool enforcement](../assets/templates/local-team.yaml).

Hooks can invoke commands, built-ins, models or evaluators on supported events. Review [control flow](advanced.md#control-flow) and [isolation](runtime.md#isolation) before granting tools. Named budgets share a ceiling. Flavors patch the base in activation order. Verify each intended combination separately.

## 10. Environment variables and secrets

Keep credentials out of YAML, arguments, URLs, prompts and reports. For supported interpolation fields use `${env.NAME}` or an auth scheme plus that expression. `token_key` holds an environment variable *name*. Use placeholders only in fields that actually expand them. A literal secret can leak even when it passes pattern checks.

```yaml
headers:
  Authorization: "Bearer ${env.SERVICE_TOKEN}"
```

Provider defaults and implicit login requirements are separate from syntactic references. Check the [secret sources](runtime.md#isolation). Treat hooks, tool installers, scripts, MCP, remote content and prompt expansion as privileged.

## 11. Formatting and validation

- Put the official editor hint for the target first. The default matches section 2. `--fix` aligns the header when validating an official target.
- Keep the order in section 2. The formatter orders agent, model and toolset fields. Use two spaces per level and indent sequences under the key.
- Use block collections and literal `|` for multiline instructions. Quote version strings, interpolations and ambiguous colon values. Avoid aliases, anchors and duplicate keys.
- Use LF with a final newline. Preserve whitespace in scalars. Do not add tabs or trailing whitespace elsewhere.

Run the entry point after each edit. See [the validation contract](validation-contract.md) for what it can prove.

## 12. Failure triage

Locate the exact YAML path. Check nesting, release availability and local references before changing values. Separate provider setup, local paths and missing dependencies from validation failures. Inspect `debug config` only on trusted local copies and redact its output. Check target release notes for removed fields before migrating. Never lower a version simply to silence a removed-key diagnostic.
