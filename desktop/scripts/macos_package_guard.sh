#!/bin/sh

# Compiled into the removal app. The PKG uses only native payloads.
fail() {
    printf 'v_ase Installer: %s\n' "$*" >&2
    exit 1
}

exists() { [ -e "$1" ] || [ -L "$1" ]; }

check_directory_chain() {
    probe=$1
    while [ "$probe" != / ] && [ -n "$probe" ]; do
        if exists "$probe"; then
            [ -d "$probe" ] && [ ! -L "$probe" ] || fail "Unsafe directory: $probe"
        fi
        probe=${probe%/*}
    done
}

check_owner() {
    state_mode=$(/usr/bin/stat -f '%Lp' "$1") || fail 'Cannot examine installer ownership.'
    [ "$(/usr/bin/stat -f '%u' "$1")" = "$(/usr/bin/id -u)" ] &&
        [ "$((0$state_mode & 022))" -eq 0 ] || fail 'The installer ownership record is not protected.'
}

check_state() {
    check_directory_chain "$state_directory"
    if exists "$state_directory"; then
        check_owner "$state_directory"
    fi
    if exists "$owned_inventory"; then
        [ -f "$owned_inventory" ] && [ ! -L "$owned_inventory" ] || fail 'Invalid installer ownership record.'
        check_owner "$owned_inventory"
    fi
}

# mtree reports unexpected files even though they do not affect its exit code.
# Either output or a nonzero result means the installed tree is not exact.
matches_inventory() {
    [ -f "$1" ] && [ ! -L "$1" ] && [ -d "$2" ] && [ ! -L "$2" ] || return 1
    comparison=$(LC_ALL=C /usr/sbin/mtree -f "$1" -p "$2" 2>&1) || return 1
    [ -z "$comparison" ]
}

receipt_exists() { /usr/sbin/pkgutil --pkg-info "$1" >/dev/null 2>&1; }
forget_receipt() { /usr/sbin/pkgutil --forget "$1" >/dev/null 2>&1; }

owns_target() {
    receipt_exists "$receipt_id" && matches_inventory "$owned_inventory" "$target"
}

check_not_running() {
    [ -z "$volume_prefix" ] || return 0
    if /usr/bin/pgrep -f '^/Applications/(v_ase/)?v_ase\.app/Contents/MacOS/v_ase([[:space:]]|$)' >/dev/null 2>&1; then
        fail 'Quit v_ase before updating or removing it.'
    fi
    if /usr/bin/pgrep -f '^/Library/Application Support/org[.]v-ase[.]desktop/Cycles/cycles([[:space:]]|$)' >/dev/null 2>&1; then
        fail 'Finish rendering with Cycles first.'
    fi
}

check_remove() {
    exists "$target" || return 0
    check_not_running
    owns_target || fail 'The package does not own this exact installation. Its files were left in place.'
}

remove_owned() {
    check_remove
    exists "$target" || return 0
    removal_stage=$(/usr/bin/mktemp -d "${target%/*}/.v-ase-remove.XXXXXX") || fail 'Could not stage removal.'
    # Roll back the rename on any failure before committing the removal.
    trap 'if exists "$removal_stage/payload" && ! exists "$target"; then /bin/mv "$removal_stage/payload" "$target" || true; fi; /bin/rmdir "$removal_stage" 2>/dev/null || true' EXIT
    trap 'exit 1' HUP INT TERM
    /bin/mv "$target" "$removal_stage/payload" || fail 'Could not move the installed component.'
    matches_inventory "$owned_inventory" "$removal_stage/payload" || fail 'The files changed during removal.'
    /bin/rm "$owned_inventory" || fail 'Could not remove the installer ownership record.'
    trap - EXIT HUP INT TERM
    /bin/rm -rf "$removal_stage/payload" && /bin/rmdir "$removal_stage" || fail "Could not clear $removal_stage."
    # Both application bundles share a receipt. Keep it for a remaining helper.
    if [ "$component" != app ] || ! exists "$volume_prefix/Applications/v_ase/Uninstall v_ase.app"; then
        forget_receipt "$receipt_id" || fail 'The old package receipt could not be cleared.'
    fi
}

guard_component() {
    action=$1 component=$2 volume_prefix=${3%/}
    state_directory="$volume_prefix/Library/Application Support/org.v-ase.desktop/Installer"
    case "$component" in
        app)
            target="$volume_prefix/Applications/v_ase.app"
            receipt_id=org.v-ase.desktop.installer.app
            ;;
        uninstaller)
            target="$volume_prefix/Applications/v_ase/Uninstall v_ase.app"
            receipt_id=org.v-ase.desktop.installer.app
            ;;
        cycles)
            target="$volume_prefix/Library/Application Support/org.v-ase.desktop/Cycles"
            receipt_id=org.v-ase.desktop.installer.cycles
            ;;
        *) fail 'Unknown installer component.' ;;
    esac
    owned_inventory="$state_directory/$component.mtree"
    check_directory_chain "${target%/*}"
    check_state
    case "$action" in
        check-remove) check_remove ;;
        remove) remove_owned ;;
        *) fail 'Unknown installer operation.' ;;
    esac
}

# Compiled into the signed GUI. Only fixed component names are accepted.
remove_selection() {
    prefix=${1%/}
    apps="$prefix/Applications/v_ase"
    support="$prefix/Library/Application Support/org.v-ase.desktop"
    shift
    preserve_helper=0
    if [ "$*" = app-keep-helper ]; then preserve_helper=1; set -- app; fi
    case "$*" in app|cycles|"cycles app"|uninstaller) ;; *) fail 'Unknown selection.' ;; esac
    keep_app=0
    keep_cycles=$preserve_helper
    if exists "$prefix/Applications/v_ase.app"; then keep_app=1; fi
    if exists "$support/Cycles"; then keep_cycles=1; fi
    for part in "$@"; do
        case "$part" in app) keep_app=0 ;; cycles) keep_cycles=0 ;; esac
    done
    # Validate every selected component before touching the first one.
    for part in "$@"; do guard_component check-remove "$part" "$prefix/" /; done
    if [ "$keep_app$keep_cycles" = 00 ]; then guard_component check-remove uninstaller "$prefix/" /; fi
    for part in "$@"; do
        if [ "$part" != uninstaller ]; then guard_component remove "$part" "$prefix/" /; fi
    done
    if [ "$keep_app$keep_cycles" = 00 ]; then
        guard_component remove uninstaller "$prefix/" /
        /bin/rmdir "$apps" 2>/dev/null || true
        /bin/rmdir "$support/Installer" "$support" 2>/dev/null || true
    fi
}
