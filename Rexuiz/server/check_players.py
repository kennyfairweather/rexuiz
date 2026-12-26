#!/usr/bin/env python3
"""
Check active players and current map on Rexuiz Coop & CTS servers via UDP getstatus.

Usage:
    ./check_players.py                      # Query Coop (26000) and CTS (26001) on 140.238.76.40
    ./check_players.py --host 127.0.0.1     # Query localhost when run on the server
    ./check_players.py --json               # Machine-readable JSON output
    ./check_players.py --check-empty coop   # Exit 0 if Coop has 0 players, 1 if occupied
"""

import argparse
import json
import re
import socket
import sys

DEFAULT_HOST = "140.238.76.40"
DEFAULT_SERVERS = [
    ("coop", 26000),
    ("cts", 26001),
]

COLOR_RE = re.compile(r"\^x[0-9a-fA-F]{3}|\^[0-9]")


def strip_colors(text: str) -> str:
    return COLOR_RE.sub("", text)


def query_server(host: str, port: int, timeout: float = 2.5) -> dict:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(b"\xff\xff\xff\xffgetstatus\n", (host, port))
        raw, _ = sock.recvfrom(8192)
    except OSError as e:
        return {"online": False, "error": str(e), "map": None, "players": []}
    finally:
        sock.close()

    lines = raw.decode("latin1", "ignore").splitlines()
    if len(lines) < 2:
        return {"online": False, "error": "malformed response", "map": None, "players": []}

    kv_parts = lines[1].lstrip("\\").split("\\")
    info = dict(zip(kv_parts[0::2], kv_parts[1::2]))

    players = []
    for line in lines[2:]:
        line = line.strip()
        if not line:
            continue
        m = re.match(r'^(-?\d+)\s+(-?\d+)\s+"(.*)"$', line)
        if m:
            players.append({
                "score": int(m.group(1)),
                "ping": int(m.group(2)),
                "name": strip_colors(m.group(3)),
            })
        else:
            players.append({"score": 0, "ping": 0, "name": strip_colors(line)})

    return {
        "online": True,
        "hostname": strip_colors(info.get("hostname", "")),
        "map": info.get("mapname", "unknown"),
        "max_players": int(info.get("sv_maxclients", 0) or 0),
        "players": players,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Check active players on Rexuiz servers.")
    ap.add_argument("--host", default=DEFAULT_HOST, help=f"Server IP/hostname (default: {DEFAULT_HOST})")
    ap.add_argument("--json", action="store_true", help="Output JSON")
    ap.add_argument(
        "--check-empty",
        choices=["coop", "cts", "all"],
        help="Exit 0 if target server(s) have 0 players, 1 if occupied or unreachable",
    )
    args = ap.parse_args()

    results = {}
    for name, port in DEFAULT_SERVERS:
        results[name] = query_server(args.host, port)

    if args.check_empty:
        targets = ["coop", "cts"] if args.check_empty == "all" else [args.check_empty]
        for t in targets:
            r = results[t]
            if not r["online"] or len(r["players"]) > 0:
                return 1
        return 0

    if args.json:
        print(json.dumps(results, indent=2))
        return 0

    total = 0
    for name, port in DEFAULT_SERVERS:
        r = results[name]
        label = f"{name.upper()} ({args.host}:{port})"
        if not r["online"]:
            print(f"{label}: OFFLINE ({r['error']})")
            continue
        cnt = len(r["players"])
        total += cnt
        maxp = f"/{r['max_players']}" if r["max_players"] else ""
        print(f"{label}: map={r['map']}  players={cnt}{maxp}")
        for p in r["players"]:
            print(f"  - {p['name']} (score: {p['score']}, ping: {p['ping']}ms)")

    print(f"Total active players: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
