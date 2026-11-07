#!/usr/bin/env python3
"""A stand-in for `aws-vpn-client` 6.x used by the test suite.

State lives in $FAKE_VPN_STATE (a JSON file). Output shapes and the
error convention (JSON on stderr, exit 1) match the real 6.2.1 client.
SAML connects return WaitingForIdentity and become Connected after
`saml_polls` calls to get-connection-status.
"""

import json
import os
import sys
from datetime import datetime, timezone

STATE = os.environ["FAKE_VPN_STATE"]


def load():
    with open(STATE) as f:
        return json.load(f)


def save(state):
    with open(STATE, "w") as f:
        json.dump(state, f)


def fail(message, code=1):
    print(json.dumps({"status": "Error", "message": message}, indent=2), file=sys.stderr)
    sys.exit(code)


def out(obj):
    print(json.dumps(obj, indent=2))


def opt(args, name):
    return args[args.index(name) + 1] if name in args else None


def main():
    args = sys.argv[1:]
    state = load()
    state.setdefault("calls", []).append(args)
    save(state)
    cmd = args[0] if args else "help"
    profiles = state["profiles"]
    conns = state.setdefault("connections", {})
    name = opt(args, "--profile-name")

    if cmd in ("--version", "-V"):
        print("aws-vpn-client 6.2.1")
    elif cmd == "list-profiles":
        out([{"profile-name": p["name"], "owned-by": "tester", "auth-type": p.get("auth", "saml"),
              "imported-at": "2026-09-16T13:49:25-05:00"} for p in profiles])
    elif cmd == "get-config":
        p = next((p for p in profiles if p["name"] == name), None)
        if not p:
            fail("Profile not found")
        print(f"client\ndev tun\nremote cvpn-endpoint-0abc123.prod.clientvpn.{p['region']}.amazonaws.com 443\n")
    elif cmd == "list-preferences":
        out({"enable-telemetry": True, "enable-user-profile-management": True,
             "max-connections": state.get("max", 5)})
    elif cmd == "put-preference":
        if opt(args, "--key") == "max-connections":
            state["max"] = int(opt(args, "--value"))
            save(state)
    elif cmd == "list-connections":
        out([{"profile-name": n, "initiated-by": "tester", "connection-status": c["status"],
              "last-updated-at": c["at"]} for n, c in conns.items()])
    elif cmd == "get-connection-status":
        if not any(p["name"] == name for p in profiles):
            fail("Profile not found")
        c = conns.get(name)
        if not c:
            out({"connection-status": "NotConnected"})
            return
        if c["status"] == "WaitingForIdentity":
            c["polls"] = c.get("polls", 0) + 1
            if c["polls"] >= state.get("saml_polls", 2):
                c["status"] = "Connected"
            save(state)
        res = {"connection-status": c["status"],
               "latest-connection-attempt": {"initiated-by": "tester", "updated-at": c["at"]}}
        if "--show-details" in args:
            res["latest-connection-attempt"]["details"] = {
                "tunnel-bytes-in": 2048, "tunnel-bytes-out": 1024,
                "transport-bytes-in": 9674, "transport-bytes-out": 11413}
        out(res)
    elif cmd == "connect":
        p = next((p for p in profiles if p["name"] == name), None)
        if not p:
            fail("Profile not found")
        if name in conns:
            fail("Profile is already connected")
        if len(conns) >= state.get("max", 5):
            fail("Maximum number of connections reached")
        at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        if p.get("auth", "saml") == "saml":
            conns[name] = {"status": "WaitingForIdentity", "at": at}
            save(state)
            out({"status": "WaitingForIdentity", "message": "Enter credentials in browser"})
        else:
            conns[name] = {"status": "Connected", "at": at}
            save(state)
            out({"status": "Connected"})
    elif cmd == "disconnect":
        if name not in conns:
            fail("Profile is not connected")
        del conns[name]
        save(state)
    elif cmd == "import-profile":
        path = opt(args, "--config-path")
        if not os.path.exists(path):
            fail("Failed to read OpenVPN config file: No such file or directory (os error 2)")
        profiles.append({"name": name, "region": "eu-west-1"})
        save(state)
        out({"status": "Success"})
    elif cmd == "delete-profile":
        if not any(p["name"] == name for p in profiles):
            fail("Profile not found")
        state["profiles"] = [p for p in profiles if p["name"] != name]
        save(state)
    elif cmd == "send-diagnostic-logs":
        out({"reference-id": "us-east-1:abc/2026-11-07.zip"})
    else:
        print(f"error: unrecognized subcommand '{cmd}'", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
