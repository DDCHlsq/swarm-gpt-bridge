# swarm-gpt-bridge

English | [简体中文](./README.zh-CN.md)

A lightweight **Google Antigravity `/swarm` × OpenAI Codex (GPT-6.2 Astra / Sol)** adapter Skill.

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
- backend worker: use 6.2 Astra Fast (xhigh)
- reviewer worker: use 6.2 Sol Fast (xhigh)
- frontend worker: use the default model
```

You can also switch a GPT proxy worker's model mid-swarm on the fly:

```text
Switch backend's GPT model to 6.2 Sol Fast (effort high) for the next turn.
```

### Supported GPT Presets

| Preset (`--worker`) | Model | `service_tier` | Default `--effort` |
| :--- | :--- | :--- | :--- |
| `astra-standard` (default) | `gpt-6.2-astra` | `default` | `xhigh` |
| `astra-fast` | `gpt-6.2-astra` | `fast` (`priority`) | `xhigh` |
| `sol-standard` | `gpt-6.2-sol` | `default` | `xhigh` |
| `sol-fast` | `gpt-6.2-sol` | `fast` (`priority`) | `xhigh` |
| `sol-ultrafast` | `gpt-6.2-sol` | `ultrafast` | `xhigh` |
| `<model>:<tier>` | Custom | Custom | `xhigh` |

> `gpt-6.2-astra` supports `default` and `fast` (`priority`) only; `ultrafast` is supported on `gpt-6.2-sol`. `--effort` supports `low`, `medium`, `high`, `xhigh` (default), `max`, and `ultra`.

---

## Repository Layout

```text
swarm-gpt-bridge/
├── SKILL.md               # Lightweight dual-role instructions (Coordinator + GPT Proxy Worker)
├── scripts/
│   └── codex-bridge       # Self-contained Codex app-server JSON-RPC v2 bridge (Python stdlib)
├── install.sh             # Safe one-click symlink/copy installer & uninstaller
├── README.md              # English documentation
├── README.zh-CN.md        # Simplified Chinese documentation
└── LICENSE                # MIT License
```

---

## License

[MIT](./LICENSE) © 2026 DDCHlsq
