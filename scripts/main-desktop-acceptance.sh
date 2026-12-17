#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Guided main-desktop acceptance helper for MacShell Plasma 0.2.0 + True Liquid Glass.
# Read-only status checks and step-by-step interactive prompts. Never restarts KWin,
# never modifies GPU/PRIME/kernel/boot configs, and prints instant rollback commands.
set -euo pipefail

BIN="${HOME}/.local/bin/macshell-plasma"
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="${XDG_STATE_HOME:-${HOME}/.local/state}/macshell-plasma/acceptance-logs"
mkdir -p "$LOG_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="${LOG_DIR}/main-acceptance-${STAMP}.log"

log() { printf '%s\n' "$*" | tee -a "$LOG"; }

log "=== MacShell Plasma Main-Desktop Guided Acceptance (${STAMP}) ==="
log "Desktop: XDG_CURRENT_DESKTOP=${XDG_CURRENT_DESKTOP:-unset} WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-unset}"
log ""
log "INSTANT EMERGENCY ROLLBACK COMMANDS (keep handy in a second terminal or TTY):"
log "  1. Global shortcut (no restart):  Ctrl+Alt+Shift+G  (switches immediately to Native Blur / Balanced)"
log "  2. IPC fallback (no restart):     ${BIN} ipc visuals fallback"
log "  3. Disable Advanced/TLG gate:     sh ${REPO_DIR}/renderer-disable.sh"
log "  4. Full renderer rollback:        sh ${REPO_DIR}/renderer-rollback.sh"
log "  5. Stop MacShell only (TTY-safe): ${BIN} stop"
log ""

if [[ "${XDG_CURRENT_DESKTOP:-}" != *KDE* ]]; then
  log "STOP: XDG_CURRENT_DESKTOP does not contain KDE. Multi-DE isolation guard active."
  exit 1
fi

log "=== 1. Passive Health & Runtime Readback ==="
"$BIN" status --json | tee -a "$LOG" || true
"$BIN" doctor --json | python3 -c '
import json, sys
d = json.load(sys.stdin)
failed = [c["name"] for c in d.get("checks", []) if c.get("status") != "ok"]
print(f"doctor ready={d.get(\"ready\")} failed={failed}")
' | tee -a "$LOG" || true
"$BIN" ipc visuals status | tee -a "$LOG" || true

if [[ "${1:-}" == "--passive" ]]; then
  log "Passive readback complete. Log saved to: ${LOG}"
  exit 0
fi

step() {
  local title="$1"
  local instructions="$2"
  printf '\n--- GATE: %s ---\n%s\n' "$title" "$instructions"
  read -r -p "Result [PASS / FAIL / SKIP]: " ans
  log "GATE | ${title} | ${ans:-SKIP}"
  "$BIN" ipc visuals status 2>/dev/null | sed 's/^/  visuals: /' | tee -a "$LOG" || true
}

step "1. Dock Hover, Magnification & Grouped Live Previews" \
  "Hover across pinned Dock icons and grouped Chrome/Helium (2 profiles). Verify smooth magnification, crisp previews, outside click-through, and no hover ghosting."

step "2. Single Super Spotlight & File Manager Focus (HyprFM / Dolphin)" \
  "Press single Super key, type a folder name, press Enter. Verify HyprFM (or Dolphin fallback) opens/raises and receives keyboard focus; press Escape to close Spotlight."

step "3. Dark <-> Light <-> Dark Cycle" \
  "Toggle Appearance Dark -> Light -> Dark in MacShell Settings. Verify MacBar, Dock, Dolphin, and Chrome/Helium GTK CSD stay readable without artifacts."

step "4. Renderer Switch & Instant Fallback (Ctrl+Alt+Shift+G)" \
  "Switch to True Liquid Glass (if approved/loaded), verify refraction & Control Center/Spotlight smoothness (60 FPS), then press Ctrl+Alt+Shift+G and confirm immediate return to Native Blur."

step "5. Fullscreen Video / Game Auto-Suspend" \
  "Play a fullscreen video (or launch a fullscreen app). Confirm refraction suspends automatically (check visuals status: fullscreenSuspended=true) and resumes cleanly when leaving fullscreen."

step "6. Real Authenticated Lock / Unlock" \
  "Lock screen via MacShell/KDE (Meta+L), unlock with real password. Confirm MacShell surfaces recover cleanly with no stale previews or stuck glass."

step "7. Multi-DE Session Isolation (Plasma <-> Niri <-> Hyprland)" \
  "Log out into Niri or Hyprland and confirm MacShell does NOT start and org.freedesktop.Notifications is untouched; return to Plasma and verify MacShell resumes normally."

log "=== Acceptance session recorded at ${LOG} ==="
