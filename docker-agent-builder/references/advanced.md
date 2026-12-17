# Designing a Docker Agent configuration

Use this page for the decisions behind [the examples](../assets/templates/). [Coverage](coverage.md) links the exact documentation and compatibility notes. All field names here target the native v1.171.0 release.

## Agent controls

- `welcome_message` is display text. Put model guidance in `instruction`. For additional project context use `add_prompt_files` only on trusted inputs. `add_prompt_files_depth` advertises nested paths, without importing their contents automatically. `add_date` and `add_environment_info` inject context on startup. Avoid sending host details unnecessarily.
- `max_iterations` bounds loops. `max_consecutive_tool_calls` addresses repetition. Use `max_tool_result_tokens` per result, `max_old_tool_call_tokens` for historical tool content and `num_history_items` for the history window. Choose a fractional `compaction_threshold` in (0, 1] or positive `compaction_threshold_tokens` at a given level. Model thresholds win over agent thresholds. `compaction_model` resolution goes from agent to model to provider, then the active model. `session_compaction: false` leaves manual `/compact` available.
- `cache.enabled` replays prior answers for matching questions. `case_sensitive` and `trim_spaces` affect matching, `path` adds persistence. Avoid replay for changing data or private cross-user work.
- `readonly` on an agent filters tool hints. A tool can still expose confidential information. Scope the underlying data and permissions. When a tool needs distinct guidance use its `instruction`. Check how `add_description_parameter` changes tool requests.
- For schema-constrained responses choose `structured_output.mode`. `native` depends on provider capabilities. `tool` uses internal tool calling and runtime validation. Use explicit properties and required lists. Harness agents cannot use tool enforcement or `compaction_model`.
- Choose `harness.type` only for an installed external CLI. The release recognizes `claude-code`, `codex`, `opencode`, `pi`, `command-code` and `antigravity`. `harness.model` is a CLI-native identifier. `effort` applies only to Claude Code, Command Code and Antigravity in this tag. `agent` and `thinking` inside the harness are opencode-specific. External CLIs supply their own tools, authorization and login. Agent toolsets on a harness can be ignored.

## Model choices

[Model selection fixture](../assets/templates/model-selection.yaml) combines three decisions that are easy to confuse.

| Decision | Placement | Behavior |
| --- | --- | --- |
| Credential availability | `models.<id>.first_available` | Ordered candidates at load time. Local providers need no API key. Keep settings on candidates. A description may accompany the list. This does not probe model health. |
| Content match | `models.<id>.routing[]` | Each rule supplies `model` and representative `examples`. Lexical matching selects a target. The parent provider/model covers misses. |
| Transient failure | `agents.<name>.fallback` | Specify `models` in order. Set `retries` for server errors and `cooldown` after rate limits. Account for data exposure to each provider. |
| Tool-dependent selection | Toolset `model` or `type: model_picker` with `models` | Check provider and model compatibility for every tool and candidate. |
| Team transition | `agents.<name>.routing` | Selects agents through hooks, independently of model matching. |

Provider ID, API dialect and model ID are separate choices. Use [the release catalog](https://github.com/docker/docker-agent/blob/v1.171.0/pkg/model/provider/catalog/providers.json) for exact IDs and token-variable names. The [coverage table](coverage.md#providers) maps all catalog entries to provider pages. Validate requested models with the target provider independently.

- Choose `openai` for API access, `chatgpt` for a supported account login and `github-copilot` for its own login flow. Set `providers.<id>.api_type` only when overriding OpenAI-compatible selection. The YAML values are `openai_responses` and `openai_chatcompletions`. An internal catalog entry's `api_type` is a different enum. For custom endpoints use [the provider fragment](authoring-guide.md#4-models-and-providers).
- Choose `anthropic` for native Anthropic, `amazon-bedrock` for AWS-hosted models and `google` for Gemini. Verify cloud identity, region and model access separately. Google uses the Interactions API in this tag. The Developer API accepts `GOOGLE_API_KEY` or `GEMINI_API_KEY`. Vertex uses Application Default Credentials. Confirm model-specific `thinking_budget` (effort or token count) and Anthropic `task_budget` support before tuning. Avoid guessing sampling parameters, especially for reasoning models.
- `dmr` is Docker Model Runner. `ollama` is another local option. Local inference needs a compatible installed model. Configure OpenAI-compatible servers such as vLLM or Rapid-MLX via a named provider. Confirm transport and model residency before processing data.
- Use `--models-gateway` or `DOCKER_AGENT_MODELS_GATEWAY` for gateway routing. Review any `bypass_models_gateway` requests as changes to data routing. Named providers can supply connection defaults, `token_key`, `provider_opts` and supported `auth` settings. Consult [workload identity](https://github.com/docker/docker-agent/blob/v1.171.0/pkg/config/latest/auth.go) for federation and its identity-token source. Keep credentials outside YAML.
- `max_tokens` limits a response, `context_window` describes capacity, `capabilities` covers image/PDF/audio/video input and `output_capabilities.image` covers image generation. Declaring a capability cannot add provider support. `parallel_tool_calls`, `track_usage`, `cost` (input, output, cache read/write per million tokens), `title_model` and `stream_idle_timeout` belong on compatible model entries. Model idle timeout overrides runtime defaults. Keep generated media and telemetry private.

## Control flow

Use [local team](../assets/templates/local-team.yaml) for results that return to the coordinator. `sub_agents` enables `transfer_task`. Add `background_agents` only for independent concurrent work. Background agents inherit policy and cannot answer approval prompts. Use `handoffs` for model-chosen conversation switches or `force_handoff` after a final reply. A control hook is a third route, sharing the transcript with the next agent. Choose explicit entry with `--agent`.

[Agent routing](../assets/templates/agent-routing.yaml) demonstrates a choice evaluator. Keep provider execution disabled for static tests.

1. Define `evaluators.<id>` with backend (`typesafe` or `openai` Decisions, or a compatible named provider), provider model ID, `instructions` and `type`. A choice needs 2–255 outcomes, a score needs 2–10 ordered levels and a boolean uses neither. Reusable evaluator providers cannot set `auth` or `api_type`. Only use documented endpoints, without userinfo, query or fragment. Score assessments do not drive routes or tool guards.
2. On the selecting agent list distinct local, non-harness destinations under `routing.allowed_agents`. A choice evaluator requires a `default_agent` from that list. Use `hooks.before_agent_run` to select before model use or `after_agent_complete` after success. One selector per event after merging. `routing_policy.routes` must map every choice to an allowed agent. Set `min_probability` in (0, 1]. The default handles uncertain evaluator selection. A malformed control transition stops the run.
3. Keep all potential transitions and forced edges acyclic. `after_agent_complete` conflicts with `force_handoff`. Control hooks accept command, builtin or evaluator selectors, never model hooks. Pinned sub-sessions (transfers, background work and fork skills) cannot use this routing. For isolated context use delegation instead.
4. For a tool assessment, use a `tool_guard` matcher with a nested `hooks` list. A boolean or choice evaluator uses `evaluator_policy.decisions`, `min_probability` and a fallback of `ask` or `deny`. Quote boolean outcome keys. Tool guards run after input transforms and before approval. An allow verdict still goes through normal policy. Guard failures block. Evaluators send task or tool data to their backend and can incur cost.

Other hook events cover session start/end/resume, user prompt/steering/follow-up, prompt and skill guards, turns, LLM calls, compaction, approvals, input/output transforms, tool use, notifications, errors, agent changes, stop and worktree creation. Use [the event contracts](https://github.com/docker/docker-agent/blob/v1.171.0/docs/configuration/hooks/index.md) for precise payloads, blocking semantics, matcher support, `on_error` and timeouts. Review agent hooks, user `settings.hooks`, `hooks.d` and CLI additions together. Do not pipe untrusted data into commands.

## Commands and skills

The [controls fixture](../assets/templates/local-controls.yaml) includes a shared prompt command and a fork skill. `commands` supports strings or mappings with `description`, `instruction`, `agent` or `url`. Inline entries take precedence over shared groups. Positional `${args[0]}` and the full `${args}` expand command text. Treat expressions and tool calls inside commands as executable. The full TUI supports browser actions and agent switches. CLI supports switches. Lean UI, ACP and HTTP differ, so use plain prompts for portability.

`skills: true` discovers local skills. A list can mix `local`, remote sources, name filters and inline definitions. Inline `name`, `description` and `instructions` travel with the config. `context: fork` creates a sub-session. Restrict inherited tools with `allowed_tools` and review any additional named `toolsets` or model override. Inspect remote sources first. Remote skill metadata has restricted overrides. Opt into shared groups via `use_skills`.

## Tool selection

| Need | Choose and constrain |
| --- | --- |
| Read or inspect | `file` for single-file operations, `filesystem` for navigation, `git` for read-only repository queries. Review `post_edit` separately since it can execute commands. `lsp` uses a local command, arguments and `file_types`. |
| Reason or ask | `think`, `calculator`, `datetime`, `random`, `user_prompt`. Avoid interactive dependencies in headless mode. See the [environment conflict](coverage.md#conflicts). |
| Share state | `todo` holds session tasks with optional `shared` access. `tasks` persists dependencies. `plan` shares a persistent scratchpad. `memory` persists values. `session_context` reads earlier history. Isolate storage by task and user. |
| Controlled execution | `script` defines typed named commands under `shell`. `shell` and `background_jobs` grant process access. `scheduler` schedules work. Keep these out of inspection-only agents. Code mode (`code_mode_tools`) wraps tools with a JavaScript interface and retains the underlying privileges. |
| Network interfaces | `fetch` takes either `allowed_domains` or `blocked_domains`. Prefer an allowlist and keep private IP access off. `api` requires a named endpoint and method, `openapi` a spec URL, `open_url` a fixed browser link, `a2a` a remote agent URL. `webhook` sends outbound data. Verify credentials and side effects before enabling. |

For MCP use `command` for trusted local stdio, `ref: docker:<catalog-id>` for Docker MCP or a local name for a reusable definition. `remote.url` supports streamable HTTP, legacy SSE and Unix sockets. Use `transport_type: streamable` for supported new endpoints. `standalone_sse` opens the optional receive stream. OAuth discovery is unavailable on Unix sockets. Sensitive header values must reference the environment. Avoid launching login flows during review.

Narrow `tools`, distinguish deferred loading (`defer`) from authorization, and limit `mcp_catalog` discovery through `allowed_servers` or `blocked_servers`. For MCP/LSP choose `lifecycle.profile` among `resilient`, `strict` and `best-effort`. Set startup and call timeouts, restart limits and backoff intentionally. `working_dir` only applies to a process. Disable tool auto-installation via `DOCKER_AGENT_AUTO_INSTALL=false` or supported per-tool `version: "off"`, distinct from the document version.

## Retrieval

Use keyword retrieval for literal names or numbers and an isolated local corpus. For semantic retrieval use `chunked-embeddings` with `embedding_model` and matching `vector_dimensions`. `semantic-embeddings` also needs `chat_model` to summarize chunks. Account for document content sent to those providers. Keep indexes out of the input corpus. Confirm `respect_vcs`, `indexing_timeout`, database location, chunk size and overlap. `chunking.code_aware` targets Go. Tune concurrency and batch size against provider quotas.

See the [static hybrid fixture](../assets/templates/hybrid-retrieval.yaml) for a named custom provider and synthetic model IDs. Combine multiple strategies with `results.fusion.strategy`. `rrf` combines ranks, `weighted` needs meaningful weights, `max` assumes comparable scores. Configure `deduplicate`, `limit` and optional reranking (`results.reranking.model`, `top_k` and `threshold`). Returning full documents increases context use. Validate with synthetic queries and known expected files. JSON Schema alone cannot verify indexing, model dimensions, ranking or answer quality.
