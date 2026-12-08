#!/usr/bin/env python3
"""Run a command with the Ucampus token loaded into env vars.

Reads ~/workspace/ucampus-tts/.portal_token.json (jwt/rt/openId) and execs
the given command with UCAMPUS_JWT / UCAMPUS_RT / UCAMPUS_OPENID set.
Token values never appear in the command line or output.
Usage: python3 with_token.py <command> [args...]
"""
import json
import os
import sys

TOKEN_FILE = os.path.expanduser("~/workspace/ucampus-tts/.portal_token.json")


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: with_token.py <command> [args...]", file=sys.stderr)
        return 2
    with open(TOKEN_FILE) as f:
        token = json.load(f)
    env = dict(os.environ)
    env["UCAMPUS_JWT"] = token.get("jwt", "")
    env["UCAMPUS_RT"] = token.get("rt", "")
    env["UCAMPUS_OPENID"] = token.get("openId", "")
    os.execvpe(sys.argv[1], sys.argv[1:], env)


if __name__ == "__main__":
    sys.exit(main())
