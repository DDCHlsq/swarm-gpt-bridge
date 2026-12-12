# swarm-gpt-bridge

[English](./README.md) | 简体中文

一套面向 **Google Antigravity `/swarm` × OpenAI Codex（GPT-6.3 Astra, GPT-6.2 Astra / Sol）** 的轻量外挂模型适配 Skill。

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

### 升级到 v0.5.0

在原仓库目录执行 `git pull --ff-only`。默认软链接安装会自动更新。用过 `--copy` 或自定义名称的用户，请再按原参数运行 `./install.sh`，包括原来的 `--target`。新开一个 `/swarm` 会话即可加载新版说明。

**模型变更**　`astra-standard` 和 `astra-fast` 现在指向 6.3。要保留 6.2，请指定 `astra-6.2-standard` 或 `astra-6.2-fast`。通过 ChatGPT 登录时，GPT-6.3 Astra [要求 Codex CLI 0.177.1 或更高版本](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)。可在仓库目录运行以下命令检查环境。

```bash
./scripts/codex-bridge --version
./scripts/codex-bridge doctor --worker astra-6.3-fast --effort xhigh
./scripts/codex-bridge models
./scripts/codex-bridge usage
```

三个诊断命令只读取信息，输出 JSON，不发起模型推理。

- `doctor` 检查 CLI 版本、服务连接、登录方式、套餐和目标模型。即使 `ok` 为真，也要留意 `warnings`。
- `models` 列出本机可见的模型、思考强度和速度档位。目录没有列出某个档位时，无法据此确认账号权限。
- `usage` 显示各额度窗口的剩余百分比和 UTC 重置时间。缺少窗口数据时，剩余额度未知。

诊断输出省略邮箱、工作区名称、凭据和余额。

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
- 后端 worker 用 6.3 Astra Standard（xhigh）
- 审查员 worker 用 6.3 Astra Fast（xhigh），核对作者交付的 commit SHA
- 前端 worker 用默认模型
```

中途也可以直接给某个 GPT 代理 worker 换模型，无需 `kill` 重建：

```text
让 backend 下一轮把 GPT 模型切到 6.2 Sol Fast，思考强度改 high。
```

### 支持的 GPT 模型预设

| 预设（`--worker`） | 底层模型 | `service_tier` | 默认 `--effort` |
| :--- | :--- | :--- | :--- |
| `astra-6.3-standard` / `astra-standard`（默认） | `gpt-6.3-astra` | `default` | `xhigh` |
| `astra-6.3-fast` / `astra-fast` | `gpt-6.3-astra` | `fast` (`priority`) | `xhigh` |
| `astra-6.2-standard` | `gpt-6.2-astra` | `default` | `xhigh` |
| `astra-6.2-fast` | `gpt-6.2-astra` | `fast` (`priority`) | `xhigh` |
| `sol-standard` | `gpt-6.2-sol` | `default` | `xhigh` |
| `sol-fast` | `gpt-6.2-sol` | `fast`（`priority`） | `xhigh` |
| `sol-ultrafast` | `gpt-6.2-sol` | `ultrafast` | `xhigh` |
| `<model>:<tier>` | 自定义 | 自定义 | `xhigh` |

### 默认值与审核结果

新任务按参数分别取值，优先级为命令行参数、环境变量、内置默认值。未指定时使用 6.3 Astra Standard 和 `xhigh`。简写 `astra` 指 6.3 Astra Fast，`sol` 指 6.2 Sol Standard。`"6.2 Astra Fast"` 等带版本的名称仍指向原版本。`--effort` 可填 `low`、`medium`、`high`、`xhigh`、`max` 或 `ultra`，实际支持情况取决于模型和账号。`resume` 忽略这两个环境变量，只有显式传参才更改原线程设置。

如果个人偏好 Fast，可在启动 Antigravity 的环境中设置以下变量，也可在分配任务时直接写明 6.3 Astra Fast XHigh。

```bash
export CODEX_BRIDGE_WORKER=astra-6.3-fast
export CODEX_BRIDGE_EFFORT=xhigh
```

- `CODEX_BRIDGE_META` 分开记录请求模型 `requested_model`、线程配置 `configured_model` 和运行模型 `actual_model`。只有完成事件或匹配本轮的 `model/rerouted` 事件能证明运行模型，缺少证据时显示 `unknown`。`rerouted` 记录是否收到转发事件。`effective_effort` 和 `effective_service_tier` 采用本轮或适用的线程回报值。Fast 可能显示为 `priority`。
- `--strict-model` 在确认模型不符时返回 1。新线程的配置不符时会在执行前停止。执行后才发现的转发无法撤回已写入的代码，重试前请检查工作区。运行模型未知时不会因此报错。
- 只有显式传入 `--fallback-standard` 且 `thread/start` 明确拒绝 Fast 时，才会在同一模型上改用 Standard 重试一次，并记录 `fallback_reason`。额度不足、超时、续聊和已经提交的任务均不自动重试。
- `review --fail-on-block` 对已完成的 `BLOCK` 或 `UNKNOWN` 返回 2，执行失败返回 1。单独出现 `[P2]` 或 `[P3]` 不再判定为通过。自定义审核提示词请要求明确输出 `Verdict: PASS` 或 `Verdict: BLOCK`。

在仓库目录执行 `python3 -m unittest discover -s tests -v` 可运行离线测试。测试使用模拟的 app-server 和临时 Git 工作区。

---

## 仓库结构

```text
swarm-gpt-bridge/
├── SKILL.md               # 轻量双角色规范（Swarm 主控 + GPT 代理 Worker）
├── scripts/
│   └── codex-bridge       # 独立内置的 Codex app-server JSON-RPC v2 桥接脚本
├── tests/                 # 离线集成测试
├── install.sh             # 安全一键安装 / 卸载脚本
├── README.md              # 英文说明
├── README.zh-CN.md        # 简体中文说明
└── LICENSE                # MIT 协议
```

---

## 开源协议

[MIT](./LICENSE) © 2026 DDCHlsq
