# CONTINENT TUNNEL - menu automatique a l'ouverture d'une session SSH interactive.
# Ne s'execute jamais pour : ssh host commande, scp, sftp, cron, scripts, outils.
# Desactivation : creer /etc/continent/no-auto-menu ou exporter CONTINENT_NO_AUTO_MENU=1.
_continent_auto_menu() {
    case "$-" in
        *i*) ;;
        *) return 0 ;;
    esac
    [ -n "${CONTINENT_NO_AUTO_MENU:-}" ] && return 0
    [ -f /etc/continent/no-auto-menu ] && return 0
    [ -t 0 ] && [ -t 1 ] || return 0
    [ "${TERM:-dumb}" = "dumb" ] && return 0
    local parent
    parent="$(ps -o comm= -p "$PPID" 2>/dev/null || true)"
    if [ -n "${SSH_CONNECTION:-}" ] || [ -n "${SSH_TTY:-}" ] || [ "$parent" = "sshd" ] || [ "$parent" = "dropbear" ]; then
        if [ -x /usr/local/sbin/continent ]; then
            clear 2>/dev/null || printf '\033[2J\033[H'
            /usr/local/sbin/continent
        fi
    fi
    return 0
}
_continent_auto_menu
unset -f _continent_auto_menu
