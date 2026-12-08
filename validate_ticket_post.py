#!/usr/bin/env python3
"""Try ticket-validate as POST (form and JSON) after the GET variant
complained that `service` was empty. Saves any successful payload to
.portal_token.json (mode 0600). Prints only code/msg and key names.
"""
import json
import os
import urllib.parse
import urllib.request

VALIDATE_URL = "https://sso.unipus.cn/sso/serviceTicket/validate"
SERVICE = "https://ucloud.unipus.cn/portal"
TICKET_FILE = os.path.expanduser("~/workspace/ucampus-tts/.sso_ticket.json")
OUT_FILE = os.path.expanduser("~/workspace/ucampus-tts/.portal_token.json")


def attempt(label, data, ctype):
    req = urllib.request.Request(
        VALIDATE_URL, data=data,
        headers={"Content-Type": ctype, "User-Agent": "Mozilla/5.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            print(label, "http:", resp.status)
    except Exception as e:
        raw = getattr(e, "read", lambda: b"")()
        raw = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        print(label, "request failed:", e)
    try:
        result = json.loads(raw)
    except Exception:
        print(label, "non-JSON, first 200 chars:", raw[:200])
        return
    print(label, "code:", result.get("code"), "| msg:", result.get("msg"))
    payload = result.get("rs") if isinstance(result.get("rs"), dict) else result
    if isinstance(payload, dict) and str(result.get("code")) == "0":
        print(label, "keys:", sorted(payload.keys()))
        with open(OUT_FILE, "w") as f:
            json.dump(payload, f)
        os.chmod(OUT_FILE, 0o600)
        ti = payload.get("tokenInfo")
        if isinstance(ti, dict):
            print(label, "tokenInfo keys:", sorted(ti.keys()))


def main():
    with open(TICKET_FILE) as f:
        rs = json.load(f)
    ticket = rs.get("serviceTicket", "")
    if not ticket:
        print("no serviceTicket")
        return
    form = urllib.parse.urlencode(
        {"serviceTicket": ticket, "service": SERVICE}).encode("utf-8")
    attempt("POST-form", form, "application/x-www-form-urlencoded")
    body = json.dumps({"serviceTicket": ticket, "service": SERVICE}).encode("utf-8")
    attempt("POST-json", body, "application/json")


if __name__ == "__main__":
    main()
