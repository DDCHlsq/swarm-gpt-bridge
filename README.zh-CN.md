# swarm-gpt-bridge

[English](./README.md) | 简体中文

一套面向 **Google Antigravity `/swarm` × OpenAI Codex（GPT-6.2 Astra / Sol）** 的轻量外挂模型适配 Skill。

Antigravity 内置的 `/swarm` 原生只能把子智能体派给它内置的模型列表。安装 `swarm-gpt-bridge` 后，当你在 `/swarm` 里点名让某个 worker 使用外部 **GPT / Codex** 模型时，`/swarm` 主控会自动拉起一个常规 AGY 代理 worker，由该 worker 加载本 Skill，通过官方 `codex app-server --stdio` 桥接脚本（`scripts/codex-bridge`）把真实任务转发给指定 GPT 模型执行，再把结果回传到 swarm 留言板。

> 如果你想在非 `/swarm` 的日常单会话里使用完整的 **Gemini 4 Neon × GPT 管做分离** 协作框架，见姊妹仓库 [neon-gpt-orchestrator](https://github.com/DDCHlsq/neon-gpt-orchestrator)。

---

## 核心机制

1. **仅在 `/swarm` 内按需生效**：参照 Antigravity 内置辅助 Skill（`swarm_pane`、`swarm_monitor`）配置 `disable-slash-command: true` 与活跃会话门控，**只在活跃的 `/swarm` 会话里** 且用户指定了内置列表之外的 GPT / Codex 模型时自动激活；普通对话零打扰。
2. **严格遵守 `/swarm` 主控纪律**：主控绝不亲自跑 `codex-bridge` 卡住自己，而是按 `/swarm` 规则 `swarm add` 一个正常 worker（不传 `model` 沿用主控模型，或使用你显式指定的 AGY 壳子模型），由它充当转发代理。
3. **不叠双层 worktree、精确审 commit、跨轮不丢上下文**：
   - 当 `/swarm` 已给写代码 worker 分配 `workspace:"share"` / `"branch"` 独立工作区时，代理 worker 直接在自己的工作区运行 `codex-bridge work`，不叠加 `--worktree`，改动直接落回 swarm 分支；
   - 审查员按作者提交的工作区路径 + commit SHA（或 base 分支）配 `--fail-on-block` 精确验收，不误审空工作区，并在留言板严格区分 `[done]` 与 `[blocked]`；
   - 每个代理 worker 记住首次拿到的 Codex `thread_id`，后续被主控或 verifier 反复 `@mention` 返工时自动走 `codex-bridge resume`，GPT 完整保留上下文。
4. **零黑魔法、原生可见**：基于 Codex 官方 `codex app-server --stdio` JSON-RPC v2 协议，自动带 `threadSource="user"` 与 `[AGY·查/写/审] swarm:<worker>` 命名，在 Codex Desktop 与用量统计中均可清晰追溯。

---

## 环境要求

- **Google Antigravity**（支持 `/swarm`）
- **Python 3**（仅依赖标准库，无需额外安装依赖）
- **OpenAI Codex CLI**（`codex` 在 `PATH` 中或位于 `~/.nvs/default/bin/codex`），并已执行 `codex login` 登录

---

## 一键安装

```bash
git clone https://github.com/DDCHlsq/swarm-gpt-bridge.git
cd swarm-gpt-bridge
./install.sh
```

默认以软链接方式安装到 `~/.gemini/config/skills/swarm-gpt-bridge`，后续在仓库目录 `git pull` 即可自动更新。

### 安装参数

```bash
# 自定义安装后的 Skill 名称
./install.sh --name my-swarm-gpt

# 使用复制模式而非软链接
./install.sh --copy

# 安装到自定义的 Antigravity skills 目录
./install.sh --target /path/to/skills

# 安全卸载由本脚本安装的 Skill
./install.sh --uninstall
```

---

## 在 `/swarm` 中的用法

装好后，正常开 `/swarm`，直接说明哪些 worker 要用 GPT / Codex 即可：

```text
/swarm 帮我重构鉴权模块：
- 后端 worker 用 6.2 Astra Fast（xhigh）
- 审查员 worker 用 6.2 Sol Fast（xhigh）
- 前端 worker 用默认模型
```

中途也可以直接给某个 GPT 代理 worker 换模型，无需 `kill` 重建：

```text
让 backend 下一轮把 GPT 模型切到 6.2 Sol Fast，思考强度改 high。
```

### 支持的 GPT 模型预设

| 预设（`--worker`） | 底层模型 | `service_tier` | 默认 `--effort` |
| :--- | :--- | :--- | :--- |
| `astra-standard`（默认） | `gpt-6.2-astra` | `default` | `xhigh` |
| `astra-fast` | `gpt-6.2-astra` | `fast`（`priority`） | `xhigh` |
| `sol-standard` | `gpt-6.2-sol` | `default` | `xhigh` |
| `sol-fast` | `gpt-6.2-sol` | `fast`（`priority`） | `xhigh` |
| `sol-ultrafast` | `gpt-6.2-sol` | `ultrafast` | `xhigh` |
| `<model>:<tier>` | 自定义 | 自定义 | `xhigh` |

> `gpt-6.2-astra` 仅支持 `default` 与 `fast`（`priority`），仅 `gpt-6.2-sol` 支持 `ultrafast`。思考强度 `--effort` 支持 `low` / `medium` / `high` / `xhigh`（默认）/ `max` / `ultra`。

---

## 仓库结构

```text
swarm-gpt-bridge/
├── SKILL.md               # 轻量双角色规范（Swarm 主控 + GPT 代理 Worker）
├── scripts/
│   └── codex-bridge       # 独立内置的 Codex app-server JSON-RPC v2 桥接脚本
├── install.sh             # 安全一键安装 / 卸载脚本
├── README.md              # 英文说明
├── README.zh-CN.md        # 简体中文说明
└── LICENSE                # MIT 协议
```

---

## 开源协议

[MIT](./LICENSE) © 2026 DDCHlsq
