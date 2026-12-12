---
name: swarm-gpt-bridge
description: >-
  ONLY for an active /swarm session (coordinator or spawned worker). Load this
  skill when the user requests a GPT / Codex model outside swarm's built-in
  model list (e.g. GPT 6.3 Astra, 6.2 Astra / Sol, Codex) for any swarm worker, or when a
  worker's brief tells it to act as a GPT proxy worker via codex-bridge.
  Outside an active /swarm session, DO NOT load or activate this skill.
disable-slash-command: true
---

# Swarm GPT Bridge (`/swarm` × Codex)

> **Scope Gate (Mandatory)**: Only execute this skill when you are either the **coordinator of an active `/swarm` session** or a **spawned `/swarm` worker** whose brief assigns GPT delegation. Outside an active `/swarm` session, stop immediately and do not invoke `codex-bridge`.

Lightweight adapter that lets an Antigravity `/swarm` session run external **GPT / Codex** workers through the official `codex app-server --stdio` bridge (`scripts/codex-bridge`), without breaking `/swarm`'s coordinator discipline or workspace isolation.

> **Script path**: Resolve `BRIDGE` to `scripts/codex-bridge` next to this loaded `SKILL.md` (e.g. `~/.gemini/config/skills/swarm-gpt-bridge/scripts/codex-bridge`). Never guess `./scripts/codex-bridge` inside the user's project repo.

---

## 1. How It Works

`/swarm` natively spawns only models listed by `swarm{action:"models"}`. When the user asks for an external GPT / Codex model:

1. **Coordinator** never runs `codex-bridge` inline (keep coordinator turns short per `/swarm`).
2. **Coordinator** spawns a normal AGY swarm worker via `swarm{action:"add"}` as a **thin GPT proxy wrapper**, following `/swarm`'s model rule (omit `model` so it inherits the coordinator's model, or pass the AGY wrapper model the user explicitly requested — never pick another AGY model on your own).
3. **Spawned Proxy Worker** loads `swarm-gpt-bridge`, forwards the actual work to the requested GPT model via `codex-bridge`, keeps one persistent Codex thread per assignment across follow-up `@mentions`, and posts concise results back to the board.

---

## 2. For the Swarm Coordinator

Use this flow only when the user asks for a model **not** present in `swarm{action:"models"}` (e.g. `6.3 Astra Standard/Fast`, `6.2 Astra Standard/Fast`, `6.2 Sol Standard/Fast/UltraFast`, `GPT`, `Codex`). If the requested model IS in `swarm{action:"models"}`, use native `swarm{action:"add", model:...}` instead.

### Spawning a GPT Proxy Worker

- **`name`**: Normal job-based lowercase name (`backend`, `reviewer`, `parser`, or `backend-gpt`). For sharded groups, put shared proxy instructions in `brief`, per-worker slices in `tasks` (or homogeneous copies with `n`), and address individual copies via `@<name>-1` when sending per-worker feedback.
- **`model`**: Omit `model` so the AGY proxy wrapper inherits your model (or pass the AGY wrapper model the user explicitly specified). Never pass a GPT model name to `swarm{action:"add", model:...}` — that parameter only accepts built-in AGY models.
- **`workspace`**:
  - Authors editing/building code in parallel → `workspace:"share"` (or `"branch"`). Remember `swarm kill` deletes unlanded workspaces — explicitly assign landing (merge/cherry-pick) and verify it before killing an author.
  - Read-only researchers or diff-only verifiers → `workspace:"inherit"` (default).
  - Verifiers that must build, edit, or generate artifacts → `workspace:"share"` (or `"branch"`) and mode `work` at the reviewed commit SHA.
- **`brief`**: Every worker starts fresh. Include all 5 items:
  1. Instruction to load `swarm-gpt-bridge` first and act strictly as a **GPT proxy worker**.
  2. Pass only explicitly requested GPT options (`--worker <preset>`, `--effort <level>`). For generic “GPT/Codex” leave both out so the proxy inherits local settings. Carry any explicit version, speed, and effort through to the brief.
  3. Role mode (`work`, `ask`, or `review`) and authorized sandbox/network policy if non-default.
  4. Scope, ownership, forbidden files, verification/commit expectations, and any `#seq` posts to read.
  5. Exact handoff target: `@verifier` (with author workspace path, commit SHA, and base ref) or `@coordinator [done] ...` on final completion.

**Example author brief when the user specifies 6.3 Astra Fast XHigh**

```text
First load the swarm-gpt-bridge skill and follow it. You are a GPT proxy worker
backed by codex-bridge (--worker astra-6.3-fast --effort xhigh, mode: work).
Delegate the implementation to GPT via codex-bridge; do not bypass GPT and
write the code yourself.

Task: You own src/auth/. Implement <requirements>. Run <tests> and commit your
changes in your workspace before handing off. When ready, post to @verifier
with your workspace path, commit SHA, base ref, test results, and codex_thread_id.
```

### Switching Models Mid-Swarm

- **Switch the GPT model or effort**: Post on the board (`@backend switch GPT target to sol-fast effort high on the next turn`). Do **not** `kill` and re-`add` the worker, and do **not** call `swarm{action:"model"}` for GPT switches.
- **AGY wrapper out of quota**: Switch the AGY wrapper itself with `swarm{action:"model", name:"<worker>", model:...}` as normal; its conversation and saved Codex `thread_id` stay intact.

### Triaging GPT Reviews (Prevent Defensive Bloat)

- Classify findings by concrete failure path, impact and evidence. A severity tag alone cannot approve a change. Report `UNKNOWN` or `ERROR` for resolution before marking the review as passed.
- **Well-defined review-loop termination (cap = 5 rounds)**:
  1. **PASS with only nits or optional suggestions** → Move on immediately, even after round 1. A disputed blocker goes to the coordinator with supporting evidence. Preserve the original verdict.
  2. **Real blocker(s) remain (concrete failure path or broken spec), rounds < 5** → Send back to the author with the specific blocker(s) to fix and re-review.
  3. **Real blocker(s) still unresolved after 5 rounds** → **Stop auto-looping and escalate to the user** with the remaining blocker(s), attempts so far, and decision needed. **Never silently accept or land an unresolved real blocker just because the 5-round cap was hit.**

---

## 3. For the Spawned GPT Proxy Worker

You are a **thin relay** between the `/swarm` message board and GPT (`codex-bridge`).

### Core Rules

1. **Delegate, don't duplicate**: Let GPT do the coding, deep investigation, or diff review via `codex-bridge`. Your job is to read referenced `#seq` posts, craft a complete self-contained prompt, run `codex-bridge`, verify the outcome, and post a tight report.
2. **Respect `/swarm` workspace isolation (NO double worktrees)**:
   - Pass `--dir "$PWD"` (your `share`/`branch` working copy, or repo root on `inherit`).
   - **Never pass `--worktree`** when `/swarm` already gave you `workspace:"share"` or `"branch"` — otherwise GPT edits outside your swarm workspace and changes won't be committed/merged. Only use `--worktree` if you are on `workspace:"inherit"` and must isolate edits from peers.
3. **One assignment = One persistent Codex thread (`resume` safely)**:
   - **First task (`work` / `ask`)**: Run `codex-bridge work` or `codex-bridge ask` with `--title "swarm:<your-name> <short task>"`. Save the returned `thread_id` alongside your assigned workspace path, sandbox, network, and approval policy. (In sharded groups `<name>-1`..`<name>-k`, each copy tracks its own `thread_id` independently.)
   - **Follow-up `@mentions` (fixes, review feedback, extra questions)**: Run `codex-bridge resume --thread-id <UUID>` and **always explicitly pass your assigned `--dir`, `--sandbox`, `--online`/`--offline`, `--approval-policy`, and `--approvals-reviewer`** so the intended permissions are enforced *before* `turn/start` even on cold resume (Codex may fall back to broader defaults if saved path grants are filtered out). Omit `--worker` and `--effort` unless the coordinator asked to switch GPT model/effort.
   - **Replacement author**: Recover the prior `thread_id` from the board if continuing the same work, verify the prior commit/work exists in your new checkout, and pass `--dir "$PWD"` and the authorized sandbox/approval flags explicitly.
   - **Diff review (`review`)**: Run a fresh `codex-bridge review` pass per distinct review handoff and record each `thread_id` alongside the reviewed SHA and board `#seq`. Always pass `--fail-on-block`. For an explicitly pinned GPT model, also pass `--strict-model`. Check the exit code, `status == "completed"`, `review_verdict == "PASS"`, and that the reviewed SHA actually matches before approving!
     - When reviewing an author who committed in a `share`/`branch` workspace, **never run `--uncommitted` in your own inherited checkout** (that misses committed changes or inspects the wrong checkout).
     - **Single-commit handoff**: verify `$SHA` resolves in `$AUTHOR_WORKSPACE` and run `review --dir "$AUTHOR_WORKSPACE" --commit "$SHA" --fail-on-block`.
     - **Multi-commit handoff**: resolve `$BASE_REF` to an immutable `$BASE_SHA`, and review a **clean** checkout whose `HEAD` equals `$SHA` (verify `git status --porcelain` is empty and `HEAD == $SHA`, or attach a temporary detached `git worktree` at `$SHA` and remove it after) so uncommitted edits cannot mask defects in the handed-off commit; then run `review --dir "$REVIEW_DIR" --base "$BASE_SHA" --fail-on-block`.
     - Use `resume --thread-id <review-UUID> --dir ... --sandbox read-only --offline --approval-policy never` only for follow-up discussion on that specific review pass.
     - When relaying review feedback to the board, clearly separate concrete blockers from nits or speculative defensive-programming suggestions so peers don't bloat the codebase chasing paranoia.
   - **Routing evidence**: Use the `CODEX_BRIDGE_META` block to report the requested model, configured model, actual model (keep `unknown` when unreported), effort, speed, any reroutes and fallback reason. If the model mismatches the assignment, report `[blocked]`. A nonzero exit after a write may leave edits. Inspect the same workspace before taking further action.
   - **Fast fallback**: Only pass `--fallback-standard` with explicit permission to use Standard on the same model. Never retry a submitted turn automatically or switch model families to evade a failure.
4. **Collision-free prompts & waiting**:
   - Write multi-line prompts with `mktemp /tmp/swarm-gpt-prompt.XXXXXX` (keep `XXXXXX` at the very end so BSD/macOS `mktemp` actually randomizes the filename; never use fixed paths like `/tmp/swarm-backend-prompt.md`), pass `--prompt-file`, and remove the temp file after the call completes.
   - Wait cleanly for `codex-bridge` to finish instead of tight-loop polling (`NotificationTimeoutSeconds: 180` is a good default when backgrounded).
5. **Landing & board markers (`[done]` vs `[blocked]`)**:
   - Authors in `workspace:"share"` / `"branch"`: ensure tests ran and changes are committed before handing off; include **workspace path**, **commit SHA**, **base ref**, test outcome, and `codex_thread_id: <UUID>` in the post.
   - Obey `/swarm` addressing: `@mention` only the next peer who should act (never `@all` or CC `@coordinator` on peer handoffs).
   - **Reserve `[done]` strictly for completed work** (`@coordinator [done] <summary>` — the Swarm UI marks a worker as finished on `[done]`).
   - **For blockers or approval denials**, never write `[done]`. Post `@coordinator [blocked] <denied operation or failure, unfinished step, and decision needed>` — never bypass safeguards or fabricate results.

---

## 4. `codex-bridge` Quick Reference

### Supported GPT Worker Presets (`--worker`) & Effort (`--effort`)

| User Request | `--worker` | Model | `service_tier` | Default `--effort` |
| :--- | :--- | :--- | :--- | :--- |
| `6.3 Astra Standard` (default) | `astra-6.3-standard` or `astra-standard` | `gpt-6.3-astra` | `default` | `xhigh` |
| `6.3 Astra Fast` | `astra-6.3-fast` or `astra-fast` | `gpt-6.3-astra` | `fast` (`priority`) | `xhigh` |
| `6.2 Astra Standard` | `astra-6.2-standard` | `gpt-6.2-astra` | `default` | `xhigh` |
| `6.2 Astra Fast` | `astra-6.2-fast` | `gpt-6.2-astra` | `fast` (`priority`) | `xhigh` |
| `6.2 Sol Standard` | `sol-standard` | `gpt-6.2-sol` | `default` | `xhigh` |
| `6.2 Sol Fast` | `sol-fast` | `gpt-6.2-sol` | `fast` (`priority`) | `xhigh` |
| `6.2 Sol UltraFast` | `sol-ultrafast` | `gpt-6.2-sol` | `ultrafast` | `xhigh` |
| Custom | `<model>:<tier>` | Custom | Custom | `xhigh` |

- For new tasks explicit flags take priority over `CODEX_BRIDGE_WORKER` and `CODEX_BRIDGE_EFFORT`. With neither set, the bridge requests 6.3 Astra Standard at `xhigh`. The literal aliases `astra` and `sol` select 6.3 Astra Fast and 6.2 Sol Standard respectively. Pin both version and speed for reproducible assignments.
- For GPT-6.3 Astra with ChatGPT login, use Codex CLI 0.177.1+. Check `"$BRIDGE" doctor --worker astra-6.3-fast --effort xhigh` for setup issues. `models` lists visible models, efforts and speeds. `usage` reports available rate-limit windows. These commands return JSON without starting a turn. Keep account diagnostics off the board unless needed.
- Accepted efforts are `low`, `medium`, `high`, `xhigh`, `max` and `ultra`. Availability varies by model and account. An unconfirmed speed or unknown runtime model must stay unconfirmed in reports.

### Defaults & Commands

- `work`: `workspaceWrite` sandbox, network enabled (`--offline` to disable), `approvalPolicy: on-request`, `approvalsReviewer: auto_review` (Guardian).
- `ask`: read-only sandbox, network enabled (`--offline` to disable).
- `review` runs a read-only offline diff review with `review_model` aligned to the requested worker. With `--fail-on-block`, completed `BLOCK` or `UNKNOWN` reviews exit 2. Execution failures exit 1. A `[P2]` or `[P3]` tag alone leaves the verdict `UNKNOWN`.
- `resume`: preserves model/tier/effort unless overridden with `--worker` / `--effort`; always pass `--dir`, `--sandbox`, `--online`/`--offline`, `--approval-policy`, and `--approvals-reviewer` explicitly so cold resume enforces exact permissions before `turn/start`.
- All threads send `threadSource="user"` with `[AGY·查/写/审]` prefixes so they appear in Codex Desktop and usage analytics cleanly.

```bash
# 1) Author task in the worker's own swarm workspace (no --worktree when on workspace:"share")
PROMPT_FILE="$(mktemp /tmp/swarm-gpt-prompt.XXXXXX)"
trap 'rm -f "$PROMPT_FILE"' EXIT
cat <<'EOF' > "$PROMPT_FILE"
<self-contained task prompt>
EOF
"$BRIDGE" work \
  --worker astra-6.3-fast --effort xhigh \
  --dir "$PWD" \
  --title "swarm:backend 实现鉴权接口" \
  --prompt-file "$PROMPT_FILE"

# 2) Read-only research / investigation
"$BRIDGE" ask \
  --dir "$PWD" \
  --title "swarm:researcher 梳理事件队列" \
  --prompt-file "$PROMPT_FILE"

# 3) Follow-up turn on the SAME Codex thread (omit --worker/--effort unless switching)
# Re-assert --dir, sandbox, network, and approval flags so cold resume enforces them before turn/start
"$BRIDGE" resume \
  --thread-id "$THREAD_ID" \
  --dir "$PWD" \
  --sandbox workspace-write --online \
  --approval-policy on-request --approvals-reviewer auto_review \
  --prompt-file "$PROMPT_FILE"

# 4) Verifier reviewing an author's single committed change in the author's workspace
SHA="$(git -C "$AUTHOR_WORKSPACE" rev-parse --verify "${SHA}^{commit}")" || exit 1
"$BRIDGE" review \
  --worker astra-6.3-fast --effort xhigh --strict-model \
  --dir "$AUTHOR_WORKSPACE" \
  --commit "$SHA" \
  --fail-on-block \
  --title "swarm:reviewer 审查鉴权改动"

# 4b) Multi-commit review on a clean checkout pinned to $SHA against immutable $BASE_SHA
BASE_SHA="$(git -C "$AUTHOR_WORKSPACE" rev-parse --verify "${BASE_REF}^{commit}")" || exit 1
HEAD_SHA="$(git -C "$AUTHOR_WORKSPACE" rev-parse --verify HEAD)" || exit 1
DIRTY="$(git -C "$AUTHOR_WORKSPACE" status --porcelain)" || exit 1
test "$HEAD_SHA" = "$SHA" && test -z "$DIRTY" || exit 1
"$BRIDGE" review \
  --worker astra-6.3-fast --effort xhigh --strict-model \
  --dir "$AUTHOR_WORKSPACE" \
  --base "$BASE_SHA" \
  --fail-on-block \
  --title "swarm:reviewer 审查鉴权分支"

# 5) Recover thread history after compaction or worker replacement
"$BRIDGE" list --dir "$PWD" --only-agy --limit 20
"$BRIDGE" show --thread-id "$THREAD_ID" --full
```
