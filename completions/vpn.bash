# bash completion for vpn (aws-vpn-cli-wrapper)
#
# Registered for `vpn` and `aws-vpn`. If you symlinked the script under another
# name, list it in VPN_COMPLETION_NAMES before sourcing this file:
#   VPN_COMPLETION_NAMES="myvpn" source /path/to/completions/vpn.bash
_vpn() {
  local cur="${COMP_WORDS[COMP_CWORD]}"
  local prev="${COMP_WORDS[COMP_CWORD-1]}"
  local commands="status all connect up disconnect down list ls import delete rm config prefs logs diag"

  local cache="${XDG_CONFIG_HOME:-$HOME/.config}/aws-vpn-cli-wrapper/profiles.json"
  local profiles=""
  if [[ -f "$cache" ]]; then
    profiles=$(python3 -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))))' "$cache" 2>/dev/null)
  fi

  if (( COMP_CWORD == 1 )); then
    mapfile -t COMPREPLY < <(compgen -W "$commands $profiles" -- "$cur")
    return
  fi
  case "$prev" in
    disconnect|down) mapfile -t COMPREPLY < <(compgen -W "all $profiles" -- "$cur") ;;
    connect|up|delete|rm|config|logs) mapfile -t COMPREPLY < <(compgen -W "$profiles" -- "$cur") ;;
    prefs) mapfile -t COMPREPLY < <(compgen -W "enable-telemetry enable-user-profile-management max-connections" -- "$cur") ;;
    import) mapfile -t COMPREPLY < <(compgen -f -X '!*.ovpn' -- "$cur"; compgen -d -- "$cur") ;;
  esac
}
# shellcheck disable=SC2086
complete -F _vpn vpn aws-vpn ${VPN_COMPLETION_NAMES:-}
