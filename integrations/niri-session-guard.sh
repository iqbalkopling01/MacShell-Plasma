#!/usr/bin/env bash
# Optional manual integration for audited iNiR writer entry points; not autoinstalled.
# Read-only validation. NIRI_SOCKET is the IPC endpoint used by `niri msg` itself.
macshell_require_niri_session() {
    [[ ! -L "${BASH_SOURCE[0]}" ]] || return 1
    local desktop=":${XDG_CURRENT_DESKTOP:-}:" runtime="${XDG_RUNTIME_DIR:-}" socket="${NIRI_SOCKET:-}"
    case "${desktop^^}" in
        *:KDE:*|*:PLASMA:*)
            printf '%s\n' '[iNiR] Appearance write skipped in KDE/Plasma; use KDE Appearance or launch iNiR from its Niri session.' >&2
            return 1 ;;
    esac
    if [[ -z "$runtime" || -z "$socket" || "$socket" != "$runtime/"* || ! -S "$socket" || ! -O "$socket" ]]; then
        printf '%s\n' '[iNiR] Appearance write skipped: an owned NIRI_SOCKET in this session runtime is required.' >&2
        return 1
    fi
    if ! command -v niri >/dev/null 2>&1 || ! command -v timeout >/dev/null 2>&1 || ! timeout 2 niri msg version >/dev/null 2>&1; then
        printf '%s\n' '[iNiR] Appearance write skipped: the Niri session IPC endpoint did not respond.' >&2
        return 1
    fi
}

# Optional receipt for an explicitly captured MacShell profile. Failure never
# prevents valid Niri theming. No receipt is issued for failed writer exits.
macshell_begin_appearance_receipt() {
    local writer="$1" helper="${XDG_DATA_HOME:-$HOME/.local/share}/macshell-plasma/integrations/appearance.py"
    [[ "$writer" == apply-gtk-theme.sh || "$writer" == switchwall.sh ]] || return 0
    [[ -f "$helper" && ! -L "$helper" ]] && command -v python3 >/dev/null && command -v jq >/dev/null || return 0
    MACSHELL_RECEIPT_TOKEN=$(python3 "$helper" writer_receipt --writer "$writer" 2>/dev/null | jq -er '.token // empty') || return 0
    MACSHELL_RECEIPT_WRITER="$writer"
    MACSHELL_RECEIPT_HELPER="$helper"
    trap 'macshell_finish_appearance_receipt "$?"' EXIT
}
macshell_finish_appearance_receipt() {
    local result="$1"
    if [[ "$result" == 0 && -n "${MACSHELL_RECEIPT_TOKEN:-}" ]]; then
        python3 "$MACSHELL_RECEIPT_HELPER" writer_receipt --writer "$MACSHELL_RECEIPT_WRITER" --token "$MACSHELL_RECEIPT_TOKEN" >/dev/null 2>&1 || true
    fi
    return "$result"
}

# Use only at an audited generator's existing write site. Hash stdin staging bytes
# BEFORE replacement; reading the destination after a writer is not provenance.
macshell_receipt_replace() {
    local name="$1" destination="$2" staged digest
    staged=$(mktemp "$(dirname "$destination")/.macshell-generated.XXXXXX") || return 1
    if ! cat > "$staged"; then rm -f "$staged"; return 1; fi
    digest=$(sha256sum "$staged"); digest=${digest%% *}
    if [[ -n "${MACSHELL_RECEIPT_TOKEN:-}" ]]; then
        python3 "$MACSHELL_RECEIPT_HELPER" writer_receipt --writer "$MACSHELL_RECEIPT_WRITER" --token "$MACSHELL_RECEIPT_TOKEN" --expected-name "$name" --expected-sha256 "$digest" >/dev/null 2>&1 || true
    fi
    if [[ -f "$destination" ]]; then chmod --reference="$destination" "$staged"; else chmod 644 "$staged"; fi
    mv -f "$staged" "$destination"
}
macshell_receipt_expect_staged() {
    local name="$1" staged="$2" digest
    [[ -n "${MACSHELL_RECEIPT_TOKEN:-}" ]] || return 0
    digest=$(sha256sum "$staged"); digest=${digest%% *}
    python3 "$MACSHELL_RECEIPT_HELPER" writer_receipt --writer "$MACSHELL_RECEIPT_WRITER" --token "$MACSHELL_RECEIPT_TOKEN" --expected-name "$name" --expected-sha256 "$digest" >/dev/null 2>&1 || true
}
macshell_receipt_expect_mode() {
    [[ -n "${MACSHELL_RECEIPT_TOKEN:-}" ]] || return 0
    python3 "$MACSHELL_RECEIPT_HELPER" writer_receipt --writer "$MACSHELL_RECEIPT_WRITER" --token "$MACSHELL_RECEIPT_TOKEN" --expected-mode "$1" >/dev/null 2>&1 || true
}
