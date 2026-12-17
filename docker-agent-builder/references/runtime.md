# Runtime and distribution

These are CLI, user settings or integration choices unless explicitly identified as agent YAML. The [matrix](coverage.md) links individual feature pages and test limits. Inspect help with the user's exact binary. The standalone spelling is `docker-agent`.

## Local workflow

Use `version`, `run --help`, `toolsets` and `serve --help` to establish capabilities. `getting-started`, `setup` and `new` guide onboarding but can change state or need credentials. `models` and `doctor` may use discovery. Avoid invoking them blindly. `debug auth --json` can expose a complete credential.

- Select a local file explicitly and set `--agent` if the entry matters. `--model` overrides selections. Use `--working-dir` to scope relative paths. For trusted inputs only, compare `debug config` with `run --dry-run`. The former can expose expanded values and internal defaults. Never save its output over the source. `debug toolsets --json` can initialize dependencies. `debug tool` actually invokes a tool.
- `flavors` are named patches. A map merges, null removes, an array replaces, `key+` appends and `key-` removes. Repeating `--flavor` applies patches in order. Validate the base first. In a disposable copy of [local controls](../assets/templates/local-controls.yaml), inspect `docker agent debug config ./local-controls.yaml --flavor concise --flavor detailed` and reverse the flags. The two instructions append in flag order. The last welcome message wins (Totals first, then Short answer in reverse). Also run each combination with `run --dry-run`. The Python validator does not resolve patches.
- `.hcl` uses HCL blocks and expressions converted by Docker Agent. For the isolated [HCL fixture](../assets/templates/local.hcl), inspect `docker agent debug config ./local.hcl` then initialize with `docker agent run ./local.hcl --dry-run`. Keep HCL away from the YAML formatter. Map HCL into reviewed YAML separately only if requested. An agent's HCL routing declaration is an attribute, while a model uses routing blocks.
- Interactive modes include full TUI, `--lean`, `--agent-picker`, slash commands, file attachments, steering, queued follow-ups and session tabs. For headless requests use `--exec`, input `-` for stdin, `--json` for machine output and `--last` for the final answer in exec mode. Choose `--prompt-file` or `--attach` for trusted local inputs. `--remote` speaks the native API. Initial local attachments and prompt files cannot be assumed to reach a remote runtime. Event commands and CLI hooks execute programs. Recordings (`--record`) and replays (`--fake`) can contain sensitive content.
- `--session` resumes by ID or relative offset. `--session-read-only` prevents new messages. `--session-db` chooses the database. `sessions diff` compares recorded sessions. `--resume-instance` addresses a terminal instance. Sessions and stored media may outlive the process.
- `--worktree` isolates Git edits, without isolating processes or credentials. Remote bases or PR options may fetch. Automatic snapshots need Git and user `settings.snapshot`. Undo restores files, never external actions. `board` uses tmux and worktrees, can leave agents running and can send prompts on card moves. `plans` manages shared plans. `alias` stores invocation defaults. None belongs under `agents` as a YAML key.

## Isolation

1. Restrict granted toolsets, filesystem roots and working directory first. `.agentsignore` blocks matching operations for supported filesystem access. `.gitignore` can hide paths in listings while permitting direct reads. Neither protects arbitrary shell, harness or MCP access.
2. Use top-level `permissions.deny`, `ask` and `allow` with reviewed tool names and argument patterns. Denials win. `runtime.safety` supplies a default, `agents.<name>.safety` can override it, user choices take precedence, and resumed sessions retain their policy. `strict` asks by default, `balanced` accepts safe calls and asks otherwise, `restricted` denies unmatched non-safe calls, and `autonomous` broadly approves. Review overrides, hooks and user settings. Never rely on approval rules as an isolation boundary.
3. `runtime.sandbox` or `--sandbox` selects Docker Sandboxes via `sbx`. Inspect mounts, workspace writes, staged skills, prompt files and inferred network access. `runtime.network_allowlist` adds hosts to the inferred set. `--template` and `--sandbox-kit` are alternatives. `--kit`, `--kit-arg` and `--no-kit` govern staging. `--cloud` implies sandboxing and `--sandbox-ttl` controls lifetime. Treat sandbox creation and kit acquisition as separate actions, even during startup diagnostics.
4. Use `budget` for shared totals and named `budgets` for agent subsets. `max_tokens` counts cumulative usage, `max_cost` needs pricing and `max_time` uses Go durations. Charges can span follow-up turns. Unpriced models contribute zero to `max_cost` unless accurate model `cost` data is supplied. Limits are checked between turns. An in-flight model or tool call continues past `max_time`, so reserve headroom for overshoot. Keep iteration and token limits even with pricing.
5. Keep user `settings`, aliases, hooks, keybindings and credential helpers in the user configuration (normally `~/.config/cagent/config.yaml`). Use `--config-dir`, `--cache-dir` and `--data-dir` to separate runtime state. These differ from the Python validator cache. `settings.experimental.mcp_events`, `mcp_skills` and `mcp_tasks` are opt-in switches under `settings.experimental`, outside agent YAML. Verify server capabilities and transport first.
6. Secret sources include environment, Compose secrets, the Docker Agent env file, supported account login, helpers and Desktop. Check `DOCKER_AGENT_ENV_<NAME>` overrides and `--env-from-file` before diagnosing conflicts. `op://` references require the 1Password CLI. Leave redaction enabled and avoid interpolating secrets into prompts or tool arguments. `TELEMETRY_ENABLED=false` controls usage reporting. `--otel` enables separate OTLP export configured through `OTEL_EXPORTER_OTLP_ENDPOINT` and associated headers. Keep message capture off and review any data leaving the process.

## Integration choices

Use `docker agent serve <mode> --help` without starting a service. Check bind address, credentials, permissions, consent handling, session ownership and network policy per mode. Prefer stdio or isolated local sockets where supported. Do not expose a server as a validation step.

| Mode | Contract and boundary |
| --- | --- |
| `mcp` | Offer agents as tools through stdio or `--http`. `--agent` narrows exposure and `--tool-name` renames a single selection. `--attach` reuses a session. This direction differs from consuming MCP toolsets. |
| `api` | Native agent and session operations, run events and streaming for a file or agents directory. Check request limits, filesystem location and token requirements. |
| `chat` | OpenAI-compatible chat completions with streaming and server-side conversation caching. Confirm the supported endpoints and auth separately from native API clients. |
| `a2a` | Remote agent interoperability, capabilities and tasks. Confirm the optional tool-approval extension with both parties. The client toolset is `type: a2a`. |
| `acp` | IDE integration using Agent Client Protocol. Verify supported auth, attachment and slash-command capabilities. Session forking and MCP-over-ACP are unavailable here. |
| `ag-ui` | Early support for streamed UI events, frontend tools and interrupt handling. No shared state in this release. |

For a Go embedding, select configuration loader, version registrations, team loader, runtime and session store deliberately. Register legacy loaders for historical YAML. The tagged source includes `NewDurableRuntime` for SDK checkpoints and recovery. Its guide still says main, so treat it as version-sensitive and check the exact SDK. It adds no agent YAML field. The experimental WASM runtime has narrower hook support.

## Evaluation and diagnostics

`eval` takes a separate evaluation directory. Use synthetic input and deterministic assertions (`equals`, `contains`, `tool_called`) before considering relevance judgments. Compare recorded results with `--baseline`. A judge can be an LLM or a named boolean evaluator via `--judge-type evaluator` and `--judge-model`. Container setup, images, environment forwarding and judge requests can execute code, download resources or spend money. An agent YAML dry-run does not run these tests. Separate syntax, schema, runtime initialization, dependency availability and behavioral evidence in the report.

## Distribution

Keep document `version` separate from `metadata.version`. Optional `metadata` includes author, description, license, readme and tags. Make an OCI candidate self-contained. Inline required instruction files, review tool installs and external team references, plan how to supply local data, and inspect credentials and hooks before sharing.

Review `share push --help` and `share pull --help` for the chosen CLI. OCI tags move. Prefer a digest for repeatable consumption. `--key` handles signing or verification, and `--encrypt` adds an encrypted copy to annotations while the YAML layer remains readable. Never rely on that option for confidentiality. Verify keys outside agent YAML. The DSSE/in-toto statement authenticates YAML and publication identity, leaving arbitrary manifest annotations unauthenticated. A successful local check grants no authority to publish or run remote agents.
