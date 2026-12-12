# swarm-gpt-bridge

English | [简体中文](./README.zh-CN.md)

A lightweight **Google Antigravity `/swarm` × OpenAI Codex (GPT-6.3 Astra, GPT-6.2 Astra / Sol)** adapter Skill.

Antigravity's built-in `/swarm` natively spawns multi-agent workers only on its own built-in models. `swarm-gpt-bridge` seamlessly extends `/swarm` so that whenever you ask for an external **GPT / Codex** model for any worker, the swarm coordinator spawns a standard AGY proxy worker that delegates the real work to GPT through the official `codex app-server --stdio` bridge (`scripts/codex-bridge`).

> Looking for a full single-thread **Manager / Executor** workflow between Gemini 4 Neon and GPT outside `/swarm`? See [neon-gpt-orchestrator](https://github.com/DDCHlsq/neon-gpt-orchestrator).

---

## How It Works

1. **Zero interference outside `/swarm`**: Mirrors Antigravity's built-in swarm helper skills (`swarm_pane`, `swarm_monitor`) with `disable-slash-command: true` and an explicit active-`/swarm` scope gate — activating **only inside an active `/swarm` session** when you request a GPT / Codex model outside `swarm{action:"models"}`.
2. **Respects `/swarm` Coordinator Discipline**: The coordinator never blocks itself running `codex-bridge` inline. Instead, it calls `swarm{action:"add"}` following `/swarm`'s normal model rule (inheriting the coordinator's model or using whatever AGY wrapper model you explicitly specify).
3. **Workspace-Aware Proxy + Persistent Codex Threads**: Each spawned GPT proxy worker loads `swarm-gpt-bridge`, runs `codex-bridge` inside its own swarm workspace (without stacking a second `--worktree` on top of `workspace:"share"`), verifies exact author commit SHAs with `--fail-on-block` during reviews, remembers its `thread_id` for `codex-bridge resume` on follow-up `@mentions`, and keeps `[done]` strictly separate from `[blocked]` on the board.
4. **Native Codex Desktop & Analytics Visibility**: Powered by `codex app-server --stdio` JSON-RPC v2 (no SQLite/rollout hacks), setting `threadSource="user"` and `[AGY·查/写/审] swarm:<worker>` titles so every swarm worker's GPT thread is visible in Codex Desktop and categorized cleanly in usage analytics.

---

## Prerequisites

- **Google Antigravity** with `/swarm`
- **Python 3** (stdlib only, no extra packages)
- **OpenAI Codex CLI** (`codex` in `PATH` or `~/.nvs/default/bin/codex`), signed in via `codex login`

---

## One-Click Install

```bash
git clone https://github.com/DDCHlsq/swarm-gpt-bridge.git
cd swarm-gpt-bridge
./install.sh
```

By default, `./install.sh` symlinks the repository into `~/.gemini/config/skills/swarm-gpt-bridge` so `git pull` updates it automatically.

### Upgrade to v0.5.0

Run `git pull --ff-only` in the clone. The default symlink picks up the update. For a copied or custom-named installation, rerun `./install.sh` with your original options, including any `--target`. Start a fresh `/swarm` session to load the updated instructions.

**Model change** — `astra-standard` and `astra-fast` now select 6.3. To retain 6.2, use `astra-6.2-standard` or `astra-6.2-fast`. With ChatGPT login, GPT-6.3 Astra [requires Codex CLI 0.177.1 or later](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex). Check the installation from the clone before assigning a review.

```bash
./scripts/codex-bridge --version
./scripts/codex-bridge doctor --worker astra-6.3-fast --effort xhigh
./scripts/codex-bridge models
./scripts/codex-bridge usage
```

These three diagnostics print JSON without starting a model turn. `doctor` checks the CLI, app-server, login type, plan and visible model catalog. Read `warnings` even if `ok` is true. `models` lists reported efforts and speeds. An unlisted speed may still be available. `usage` shows the remaining percentages and UTC resets of reported quota windows. Missing windows do not mean zero remaining. These commands omit email, workspace names, credentials and balances.

### Installer Options

```bash
# Install with a custom skill name
./install.sh --name my-swarm-gpt

# Copy files instead of symlinking
./install.sh --copy

# Install into a custom Antigravity skills root
./install.sh --target /path/to/skills

# Uninstall a managed install cleanly
./install.sh --uninstall
```

---

## Usage Inside `/swarm`

Once installed, just start `/swarm` as usual and specify which workers should run on GPT / Codex:

```text
/swarm Refactor the authentication module:
- backend worker: use 6.3 Astra Standard (xhigh)
- reviewer worker: use 6.3 Astra Fast (xhigh), verify the exact author commit
- frontend worker: use the default model
```

You can also switch a GPT proxy worker's model mid-swarm on the fly:

```text
Switch backend's GPT model to 6.2 Sol Fast (effort high) for the next turn.
```

### Supported GPT Presets

| Preset (`--worker`) | Model | `service_tier` | Default `--effort` |
| :--- | :--- | :--- | :--- |
| `astra-6.3-standard` / `astra-standard` (default) | `gpt-6.3-astra` | `default` | `xhigh` |
| `astra-6.3-fast` / `astra-fast` | `gpt-6.3-astra` | `fast` (`priority`) | `xhigh` |
| `astra-6.2-standard` | `gpt-6.2-astra` | `default` | `xhigh` |
| `astra-6.2-fast` | `gpt-6.2-astra` | `fast` (`priority`) | `xhigh` |
| `sol-standard` | `gpt-6.2-sol` | `default` | `xhigh` |
| `sol-fast` | `gpt-6.2-sol` | `fast` (`priority`) | `xhigh` |
| `sol-ultrafast` | `gpt-6.2-sol` | `ultrafast` | `xhigh` |
| `<model>:<tier>` | Custom | Custom | `xhigh` |

### Defaults and verification

For new tasks, flags override `CODEX_BRIDGE_WORKER` and `CODEX_BRIDGE_EFFORT` independently. Without either, the bridge requests 6.3 Astra Standard at `xhigh`. The short names `astra` and `sol` select 6.3 Astra Fast and 6.2 Sol Standard. Natural names such as `"6.2 Astra Fast"` stay pinned. Effort choices are `low`, `medium`, `high`, `xhigh`, `max` and `ultra`, subject to catalog support. `resume` ignores both environment defaults and keeps thread settings unless explicitly overridden.

To make Fast your personal default, set these variables in the environment that launches Antigravity, or specify 6.3 Astra Fast XHigh in the worker brief.

```bash
export CODEX_BRIDGE_WORKER=astra-6.3-fast
export CODEX_BRIDGE_EFFORT=xhigh
```

- `CODEX_BRIDGE_META` separates `requested_model`, `configured_model` and `actual_model`. The last requires runtime evidence from the completed turn or a matching `model/rerouted` event. Without it, the value is `unknown`. `rerouted` records observed notifications. `effective_effort` and `effective_service_tier` use the reported turn or applicable thread settings. Fast may appear as `priority`.
- `--strict-model` rejects confirmed mismatches. It can stop before a new turn if thread configuration differs. A mismatch detected later exits 1 and cannot undo writes. Unknown runtime identity is allowed. Inspect the workspace before retrying.
- `--fallback-standard` allows one retry on the same model if `thread/start` explicitly rejects Fast. It records `fallback_reason`. There is no automatic retry on quota errors, timeouts, `resume` or after a turn has been submitted.
- `review --fail-on-block` exits 2 for completed `BLOCK` or `UNKNOWN` reviews and 1 for execution failures. A `[P2]` or `[P3]` tag alone no longer counts as a pass. For a custom prompt, request an explicit `Verdict: PASS` or `Verdict: BLOCK`.

Run the offline tests with `python3 -m unittest discover -s tests -v`. They use a simulated app-server and temporary Git workspaces.

---

## Repository Layout

```text
swarm-gpt-bridge/
├── SKILL.md               # Lightweight dual-role instructions (Coordinator + GPT Proxy Worker)
├── scripts/
│   └── codex-bridge       # Self-contained Codex app-server JSON-RPC v2 bridge (Python stdlib)
├── tests/                 # Offline integration tests
├── install.sh             # Safe one-click symlink/copy installer & uninstaller
├── README.md              # English documentation
├── README.zh-CN.md        # Simplified Chinese documentation
└── LICENSE                # MIT License
```

---

## License

[MIT](./LICENSE) © 2026 DDCHlsq
