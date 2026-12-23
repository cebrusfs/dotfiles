#!/usr/bin/env bash
# vim: syntax=sh:

function log() {
    local COLOR='\033[0;35m'
    local NO_COLOR='\033[0m'
    printf "%b>> %s%b\n" "${COLOR}" "${1}" "${NO_COLOR}"
}

function print_stage() {
    local COLOR='\033[0;36m'
    local NO_COLOR='\033[0m'
    echo ""
    echo -e "${COLOR}======================================================================${NO_COLOR}"
    echo -e "${COLOR}  $1  ${NO_COLOR}"
    echo -e "${COLOR}======================================================================${NO_COLOR}"
    echo ""
}

function error() {
    local COLOR='\033[1;31m'
    local NO_COLOR='\033[0m'
    printf "%b[ERROR] %s%b\n" "${COLOR}" "${1}" "${NO_COLOR}"
    exit 1
}

function warn() {
    local COLOR='\033[1;33m'
    local NO_COLOR='\033[0m'
    printf "%b[WARN] %s%b\n" "${COLOR}" "${1}" "${NO_COLOR}" >&2
}

function apply_antigravity_settings() {
    log "Sync Antigravity CLI settings"
    if check_command python3; then
        python3 config/agent/antigravity/sync-settings.py --apply --if-present
    elif check_command uv; then
        uv run --quiet --no-project --managed-python --python cpython python config/agent/antigravity/sync-settings.py --apply --if-present
    else
        error "python3 or uv is required to sync Antigravity CLI settings"
    fi
}

function apply_claude_desktop_config() {
    log "Sync Claude Desktop config"
    if check_command python3; then
        python3 config/agent/claude/sync-desktop-config.py --apply --if-present
    elif check_command uv; then
        uv run --quiet --no-project --managed-python --python cpython python config/agent/claude/sync-desktop-config.py --apply --if-present
    else
        error "python3 or uv is required to sync Claude Desktop config"
    fi
}

function apply_codex_config() {
    log "Sync Codex config"
    if check_command uv; then
        # Track uv's latest stable CPython instead of pinning a minor version;
        # this is expected to move beyond 3.14 when uv promotes a newer stable.
        uv run --quiet --no-project --managed-python --python cpython python config/agent/codex/sync-config.py --apply
    elif check_command python3 && python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then
        python3 config/agent/codex/sync-config.py --apply
    else
        error "uv or Python 3.11+ is required to sync Codex config"
    fi
}

function pushd() {
    command pushd "$@" >/dev/null || return
}

function popd() {
    command popd "$@" >/dev/null || return
}

function is_osx() {
    [[ "$OSTYPE" == darwin* ]]
}

function is_linux() {
    [[ "$OSTYPE" == linux* ]]
}

function is_glinux() {
    if [[ -f /etc/glinux_version ]] || grep -q "go/glinux" /etc/os-release 2>/dev/null; then
        return 0
    fi
    return 1
}

function is_x86_64() {
    local arch
    arch=$(uname -m)
    [[ "$arch" == x86_64 ]]
}
function is_arm() {
    local arch
    arch=$(uname -m)
    # TODO: arm32
    [[ "$arch" == aarch64* ]]
}

function check_command() {
    command -v "$1" &>/dev/null
}

_PKG_MANAGER=""

function _detect_pkg_manager() {
    if [[ -n "$_PKG_MANAGER" ]]; then
        return 0
    fi

    if check_command apt && check_command dpkg-query; then
        _PKG_MANAGER="apt"
    elif check_command dnf && check_command rpm; then
        _PKG_MANAGER="dnf"
    else
        _PKG_MANAGER="unknown"
    fi
}

function is_pkg_installed() {
    _detect_pkg_manager

    if [[ "$_PKG_MANAGER" == "apt" ]]; then
        dpkg-query -W --showformat='${Status}\n' "$1" 2>/dev/null |
            grep -q "install ok installed"
    elif [[ "$_PKG_MANAGER" == "dnf" ]]; then
        rpm -q "$1" >/dev/null 2>&1
    else
        return 1
    fi
}

# How to run commands as root: "direct", "sudo", or "none". Detected once so an
# interactive host asks for the password at most once.
_ROOT_MODE=""

function _detect_root_mode() {
    if [[ -n "$_ROOT_MODE" ]]; then
        return 0
    fi

    if [[ "$EUID" -eq 0 ]]; then
        _ROOT_MODE="direct"
    elif ! check_command sudo; then
        _ROOT_MODE="none"
    elif sudo -n true 2>/dev/null; then
        _ROOT_MODE="sudo"
    elif [[ -t 0 && -t 1 ]] && sudo -v; then
        # Prompt only on a terminal; unattended runs must not hang on a password.
        _ROOT_MODE="sudo"
    else
        _ROOT_MODE="none"
    fi
}

function has_root() {
    _detect_root_mode
    [[ "$_ROOT_MODE" != "none" ]]
}

function as_root() {
    _detect_root_mode
    case "$_ROOT_MODE" in
    direct) "$@" ;;
    sudo) sudo "$@" ;;
    *) return 1 ;;
    esac
}

MISSING_PACKAGES=()
_APT_UPDATED=""

# Install a package, or record it in MISSING_PACKAGES and carry on. Everything
# else in the bootstrap lives in $HOME and works without root.
# Usage: linux_install <package> [command it provides]
function linux_install() {
    local package="$1" cmd="${2:-$1}"

    if ! is_linux; then
        return 0
    fi

    if check_command "$cmd" || is_pkg_installed "$package"; then
        return 0
    fi

    _detect_pkg_manager
    if [[ "$_PKG_MANAGER" == "unknown" ]] || ! has_root; then
        warn "Cannot install '$package' (no root access or no apt/dnf), skipping"
        MISSING_PACKAGES+=("$package")
        return 0
    fi

    log "Installing package '$package'"
    if [[ "$_PKG_MANAGER" == "apt" ]]; then
        # Fresh cloud images ship without package lists.
        if [[ -z "$_APT_UPDATED" ]]; then
            as_root apt-get update || warn "apt-get update failed"
            _APT_UPDATED=1
        fi
        as_root apt-get install -y "$package" || MISSING_PACKAGES+=("$package")
    else
        as_root dnf install -y "$package" || MISSING_PACKAGES+=("$package")
    fi
    # TODO: Support using pacman (archlinux)
}

function report_missing_packages() {
    if [[ "${#MISSING_PACKAGES[@]}" -eq 0 ]]; then
        return 0
    fi

    local manager="apt"
    if [[ "$_PKG_MANAGER" == "dnf" ]]; then
        manager="dnf"
    fi
    warn "Missing system packages: ${MISSING_PACKAGES[*]}"
    warn "Ask an administrator to run: sudo $manager install ${MISSING_PACKAGES[*]}"
}
