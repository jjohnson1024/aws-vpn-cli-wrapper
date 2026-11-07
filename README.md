# aws-vpn-cli-wrapper

A terminal front-end for **AWS VPN Client 6.x** that mimics the UX of
[jlars22/aws-vpn-cli](https://github.com/jlars22/aws-vpn-cli), but drives the
client's own native CLI (`aws-vpn-client`) instead of running OpenVPN by hand.

Because the 6.x client runs tunnels through its own privileged daemon, this
wrapper needs **no sudo, no local SAML server, and no DNS scripts**. SSO opens
in your browser via the client itself; the wrapper waits until the tunnel is up.

## Requirements

- [AWS VPN Client](https://aws.amazon.com/vpn/client-vpn-download/) 6.x (tested with 6.2.1 on macOS).
  The installer puts the CLI at `/usr/local/bin/aws-vpn-client`.
- Python 3.8+ (standard library only)
- [fzf](https://github.com/junegunn/fzf) (optional, for the interactive picker; falls back to a numbered menu)

## Install

```bash
ln -s "$(pwd)/vpn" ~/.local/bin/vpn
```

Prefer another name (say you have several VPN clients)? Name the symlink
whatever you like; help text and hints use the name you invoke it by:

```bash
ln -s "$(pwd)/vpn" ~/.local/bin/aws-vpn
```

Shell completion is registered for both `vpn` and `aws-vpn`:

```bash
# bash, in ~/.bashrc
source /path/to/aws-vpn-cli-wrapper/completions/vpn.bash
# zsh, somewhere on your $fpath
ln -s /path/to/aws-vpn-cli-wrapper/completions/_vpn ~/.zsh/completions/_vpn
```

For any other symlink name:

```bash
# bash: set before sourcing
VPN_COMPLETION_NAMES="myvpn" source /path/to/aws-vpn-cli-wrapper/completions/vpn.bash
# zsh: after compinit
compdef _vpn myvpn
```

## Usage

```console
$ vpn                          # interactive picker (connect or disconnect)
$ vpn <profile>                # connect, or disconnect if already connected
$ vpn connect <profile>        # connect only (--auth-user-pass FILE for non-SAML)
$ vpn all                      # connect every profile (stops at max-connections)
$ vpn status [-d]              # active connections, uptime; -d adds traffic counters
$ vpn disconnect [profile|all] # disconnect (picks automatically if only one)
$ vpn list                     # profiles; ● marks connected ones
$ vpn import <file.ovpn> [--name N] [--global]
                               # add a profile from an .ovpn file
$ vpn delete <profile> [-y]    # remove a profile
$ vpn config <profile>         # print a profile's OpenVPN config
$ vpn prefs [key [value]]      # show/set preferences (setting usually needs sudo)
$ vpn logs [profile]           # follow the client CLI log, optionally filtered
$ vpn diag                     # send diagnostic logs to AWS Support
$ vpn --version
```

Profiles can be referred to by slug (`My VPN - No DNS` → `my-vpn-no-dns`) or by
their exact name. Aliases: `ls`, `up`, `down`, `rm`.

### Multiple connections

The 6.x client caps simultaneous tunnels with the `max-connections` preference
(1–5). Check it with `vpn prefs`, raise it with:

```bash
sudo vpn prefs max-connections 5
```

## Differences from aws-vpn-cli

| aws-vpn-cli (5.x) | this wrapper (6.x) |
| --- | --- |
| Runs `acvc-openvpn` under sudo | Calls `aws-vpn-client`; the client's daemon owns tunnels |
| Local SAML server on :35001 | Client handles SSO in your browser |
| `vpn setup-sudo` | Not needed (prints a note) |
| Own copies of configs in `~/.config/aws-vpn-cli` | Profiles live in the client; only a small cache in `~/.config/aws-vpn-cli-wrapper/profiles.json` (slugs, regions, for completion) |
| `vpn logs` tails OpenVPN log | Tails `~/.config/AWSVPNClient/logs/aws_vpn_client_cli_*.log` (daemon logs are root-only) |
| `vpn import` copies GUI profiles into its own folder | No import step: profiles are read live from the client. `vpn import <file.ovpn>` only adds new ones |
| — | `connect`, `delete`, `config`, `prefs`, `diag` |

Tunnels persist after the wrapper exits and are visible in the GUI too.

## Configuration

| Env var | Default | Purpose |
| --- | --- | --- |
| `AWS_VPN_CLIENT` | found on `PATH` | Path to the `aws-vpn-client` binary |
| `VPN_CONNECT_TIMEOUT` | `120` | Seconds to wait for SSO + tunnel |
| `NO_COLOR` | unset | Disable colors |

## Tests

```bash
python3 -m unittest discover -s tests
```

The suite runs `vpn` end-to-end against `tests/fake_aws_vpn_client.py`, which
mimics the 6.2.1 CLI's JSON output and error convention (JSON on stderr, exit 1),
including SAML's `WaitingForIdentity` → `Connected` transition.
