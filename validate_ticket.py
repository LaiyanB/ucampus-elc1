#!/usr/bin/env python3
"""Exchange the SSO serviceTicket for the portal JWT.

Reads .sso_ticket.json (written by sso_login.py), calls the ticket-validate
endpoint, and saves the result to .portal_token.json (mode 0600).
Only status and key names are printed; no token values are printed.
"""
import base64
import json
import os
import sys
import urllib.parse
import urllib.request

VALIDATE_URL = "https://sso.unipus.cn/sso/serviceTicket/validate"
SERVICE = "https://ucloud.unipus.cn/portal"
TICKET_FILE = os.path.expanduser("~/workspace/ucampus-tts/.sso_ticket.json")
OUT_FILE = os.path.expanduser("~/workspace/ucampus-tts/.portal_token.json")


def decode_jwt_payload(jwt: str):
    """Decode a JWT payload without verifying (openId lives in it)."""
    try:
        parts = jwt.split(".")
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
    except Exception:
        return {}


def main() -> int:
    with open(TICKET_FILE) as f:
        rs = json.load(f)
    ticket = rs.get("serviceTicket", "")
    if not ticket:
        print("no serviceTicket in ticket file")
        return 2
    qs = urllib.parse.urlencode({"ticket": ticket, "service": SERVICE})
    req = urllib.request.Request(
        VALIDATE_URL + "?" + qs,
        headers={"User-Agent": "Mozilla/5.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            print("http:", resp.status)
    except Exception as e:
        raw = getattr(e, "read", lambda: b"")()
        raw = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        print("request failed:", e)
    try:
        result = json.loads(raw)
    except Exception:
        print("non-JSON response, first 300 chars:", raw[:300])
        return 1
    print("code:", result.get("code"), "| msg:", result.get("msg"),
          "| error:", result.get("error"))
    payload = result.get("rs") if isinstance(result.get("rs"), dict) else result
    if isinstance(payload, dict):
        print("keys:", sorted(payload.keys()))
        jwt = payload.get("jwt", "")
        if jwt:
            claims = decode_jwt_payload(jwt)
            print("jwt payload keys:", sorted(claims.keys()))
            open_id = claims.get("openId") or claims.get("sub") or claims.get("userId")
            if open_id:
                payload["openId"] = open_id
                print("openId present: True")
        with open(OUT_FILE, "w") as f:
            json.dump(payload, f)
        os.chmod(OUT_FILE, 0o600)
        for k in ("jwt", "rt", "openId"):
            v = payload.get(k)
            print(k, "present:", bool(v), "| len:", len(str(v)) if v else 0)
        ti = payload.get("tokenInfo")
        if isinstance(ti, dict):
            print("tokenInfo keys:", sorted(ti.keys()))
            for k in ("jwt", "rt", "openId"):
                v = ti.get(k)
                print("tokenInfo." + k, "present:", bool(v),
                      "| len:", len(str(v)) if v else 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
