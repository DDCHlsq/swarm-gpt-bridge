#!/usr/bin/env bash
set -euo pipefail

# One-click installer for swarm-gpt-bridge Antigravity Skill.
# Safe ownership checks: never deletes unrelated skills or its own source repo.

SKILL_NAME="swarm-gpt-bridge"
TARGET_ROOT="${HOME}/.gemini/config/skills"
TARGET_CUSTOM=0
MODE="symlink"
UNINSTALL=0
MARKER_FILE=".swarm-gpt-bridge-managed"

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Install the swarm-gpt-bridge Skill into Antigravity's skills directory so
/swarm sessions can spawn GPT / Codex proxy workers via codex-bridge.

Options:
  --name <name>     Skill name: lowercase kebab-case [a-z0-9-] (default: swarm-gpt-bridge)
  --target <dir>    Target skills root (default: ~/.gemini/config/skills)
  --copy            Copy files instead of creating a symlink
  --uninstall       Remove an installed skill managed by this installer
  -h, --help        Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --name)
      SKILL_NAME="${2:?--name requires a value}"
      shift 2
      ;;
    --target)
      TARGET_ROOT="${2:?--target requires a value}"
      TARGET_CUSTOM=1
      shift 2
      ;;
    --copy)
      MODE="copy"
      shift
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

# 1. Strict kebab-case single-segment skill name validation (1..64 chars, no consecutive hyphens)
if [[ ${#SKILL_NAME} -gt 64 || ! "${SKILL_NAME}" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]]; then
  echo "Error: invalid --name '${SKILL_NAME}'. Use lowercase single-segment kebab-case (1-64 chars, e.g. 'swarm-gpt-bridge')." >&2
  exit 1
fi

# Reserve built-in Antigravity swarm skill names to avoid shadowing the coordinator
case "${SKILL_NAME}" in
  swarm|swarm-pane|swarm-monitor|swarm-narrator)
    echo "Error: --name '${SKILL_NAME}' is reserved to avoid shadowing Antigravity's built-in /swarm skills." >&2
    exit 1
    ;;
esac

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required." >&2
  exit 1
fi

SCRIPT_DIR="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$(dirname "${BASH_SOURCE[0]}")")"

# 2. Prevent installing onto, enclosing, or inside the source repository BEFORE mkdir/staging
python3 -c '
import os, sys
src = os.path.realpath(sys.argv[1])
target_root = os.path.realpath(os.path.abspath(os.path.expanduser(sys.argv[2])))
dest = os.path.join(target_root, sys.argv[3])
dest_real = os.path.realpath(dest) if os.path.exists(dest) and not os.path.islink(dest) else dest
if (
    dest_real == src
    or src.startswith(dest_real + os.sep)
    or dest_real.startswith(src + os.sep)
    or target_root == src
    or target_root.startswith(src + os.sep)
):
    sys.exit(f"Error: target path ({dest}) overlaps source repo ({src}). Refusing to install into or around source repo.")
' "${SCRIPT_DIR}" "${TARGET_ROOT}" "${SKILL_NAME}"

mkdir -p "${TARGET_ROOT}"
TARGET_ROOT_REAL="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "${TARGET_ROOT}")"
DEST="${TARGET_ROOT_REAL}/${SKILL_NAME}"

# Helper: check whether an existing DEST is owned/managed by this repo
is_managed_dest() {
  local target="$1"
  if [[ -L "${target}" ]]; then
    local link_real
    link_real="$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "${target}")"
    [[ "${link_real}" == "${SCRIPT_DIR}" ]]
    return $?
  fi
  if [[ -d "${target}" && -f "${target}/${MARKER_FILE}" ]]; then
    return 0
  fi
  return 1
}

if [[ "${UNINSTALL}" -eq 1 ]]; then
  if [[ ! -L "${DEST}" && ! -e "${DEST}" ]]; then
    echo "Nothing to remove at ${DEST}"
    exit 0
  fi
  if ! is_managed_dest "${DEST}"; then
    echo "Error: ${DEST} was not installed by swarm-gpt-bridge (missing symlink or ${MARKER_FILE}). Refusing to remove." >&2
    exit 1
  fi
  rm -rf "${DEST}"
  echo "Removed managed skill: ${DEST}"
  exit 0
fi

# Prerequisites check
if ! command -v codex >/dev/null 2>&1 && [[ ! -x "${HOME}/.nvs/default/bin/codex" ]]; then
  echo "Warning: 'codex' CLI not found in PATH (or ~/.nvs/default/bin/codex)." >&2
  echo "Install Codex CLI and sign in with 'codex login' before invoking codex-bridge." >&2
fi

if [[ ! -x "${SCRIPT_DIR}/scripts/codex-bridge" ]]; then
  echo "Warning: ${SCRIPT_DIR}/scripts/codex-bridge is not executable." >&2
fi

# Ownership check before replacing an existing destination
if [[ -L "${DEST}" || -e "${DEST}" ]]; then
  if ! is_managed_dest "${DEST}"; then
    echo "Error: ${DEST} already exists and is not managed by swarm-gpt-bridge. Choose another --name or remove it manually." >&2
    exit 1
  fi
fi

# Build safely in a sibling temp path and swap with rollback protection
STAGING="$(mktemp -d "${TARGET_ROOT_REAL}/.${SKILL_NAME}.staging.XXXXXX")"
BACKUP=""
cleanup_staging() {
  if [[ -n "${BACKUP}" && ( -L "${BACKUP}" || -e "${BACKUP}" ) && ! -L "${DEST}" && ! -e "${DEST}" ]]; then
    mv "${BACKUP}" "${DEST}" || true
  fi
  if [[ -L "${STAGING}" || -e "${STAGING}" ]]; then
    rm -rf "${STAGING}"
  fi
}
trap cleanup_staging EXIT

swap_into_dest() {
  if [[ -L "${DEST}" || -e "${DEST}" ]]; then
    BACKUP="${TARGET_ROOT_REAL}/.${SKILL_NAME}.backup.$$"
    mv "${DEST}" "${BACKUP}"
  fi
  mv "${STAGING}" "${DEST}"
  if [[ -n "${BACKUP}" && ( -L "${BACKUP}" || -e "${BACKUP}" ) ]]; then
    rm -rf "${BACKUP}"
    BACKUP=""
  fi
}

render_skill_md() {
  local src_md="$1"
  local dst_md="$2"
  local sname="$3"
  python3 -c '
import pathlib, sys
src, dst, name = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
content = src.read_text(encoding="utf-8")
lines = content.splitlines(keepends=True)
out = []
in_fm = False
for idx, ln in enumerate(lines):
    if idx == 0 and ln.strip() == "---":
        in_fm = True
        out.append(ln)
        continue
    if in_fm and ln.strip() == "---":
        in_fm = False
        out.append(ln)
        continue
    if in_fm and ln.startswith("name: "):
        out.append(f"name: {name}\n")
    else:
        out.append(ln.replace("swarm-gpt-bridge", name))
dst.write_text("".join(out), encoding="utf-8")
' "${src_md}" "${dst_md}" "${sname}"
}

if [[ "${MODE}" == "symlink" && "${SKILL_NAME}" == "swarm-gpt-bridge" ]]; then
  rm -rf "${STAGING}"
  ln -s "${SCRIPT_DIR}" "${STAGING}"
  swap_into_dest
  echo "Linked skill '${SKILL_NAME}' -> ${DEST} (updates automatically on git pull)"
elif [[ "${MODE}" == "symlink" ]]; then
  render_skill_md "${SCRIPT_DIR}/SKILL.md" "${STAGING}/SKILL.md" "${SKILL_NAME}"
  ln -s "${SCRIPT_DIR}/scripts" "${STAGING}/scripts"
  printf 'managed_by=swarm-gpt-bridge\nsource=%s\nmode=custom-symlink\n' "${SCRIPT_DIR}" > "${STAGING}/${MARKER_FILE}"
  swap_into_dest
  echo "Installed custom-named skill '${SKILL_NAME}' -> ${DEST}"
  echo "Note: scripts/ updates via git pull; re-run ./install.sh --name ${SKILL_NAME} after updating SKILL.md."
else
  render_skill_md "${SCRIPT_DIR}/SKILL.md" "${STAGING}/SKILL.md" "${SKILL_NAME}"
  cp -R "${SCRIPT_DIR}/scripts" "${STAGING}/scripts"
  chmod +x "${STAGING}/scripts/codex-bridge"
  printf 'managed_by=swarm-gpt-bridge\nsource=%s\nmode=copy\n' "${SCRIPT_DIR}" > "${STAGING}/${MARKER_FILE}"
  swap_into_dest
  echo "Copied skill '${SKILL_NAME}' -> ${DEST}"
fi

UNINSTALL_CMD="\"${SCRIPT_DIR}/install.sh\" --name \"${SKILL_NAME}\""
if [[ "${TARGET_CUSTOM}" -eq 1 ]]; then
  UNINSTALL_CMD="${UNINSTALL_CMD} --target \"${TARGET_ROOT_REAL}\""
fi
UNINSTALL_CMD="${UNINSTALL_CMD} --uninstall"

cat <<EOF

Done!
- Inside any Antigravity /swarm session, simply mention a GPT/Codex model (e.g. "use GPT-6.3 Astra Fast with xhigh effort for code review").
- With ChatGPT login, GPT-6.3 Astra requires Codex CLI 0.177.1+.
- Check your setup with "${DEST}/scripts/codex-bridge" doctor --worker astra-6.3-fast --effort xhigh
- This skill activates ONLY inside /swarm and stays dormant in normal chats.
- To uninstall: ${UNINSTALL_CMD}
EOF
