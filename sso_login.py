#!/usr/bin/env python3
"""Ucampus SSO login from the VM.

Transient credentials only: phone/password come from the UCAMPUS_PHONE and
UCAMPUS_PASSWORD environment variables, never written to disk or printed.
AES params come from Unipus' own public login script (usso.min.js):
key hex 8AD70B641C024C7ADA2ECD082EC0334F, IV bytes 1..16, AES-128-CBC/PKCS7,
ciphertext hex uppercase. Both username and password are encrypted.
On success the response (serviceTicket etc.) is saved to .sso_ticket.json
(mode 0600) for the next step; only code/msg are printed.
"""
import json
import os
import subprocess
import sys
import urllib.request

SSO_LOGIN_URL = "https://sso.unipus.cn/sso/0.1/sso/cip/login"
KEY_HEX = "8AD70B641C024C7ADA2ECD082EC0334F"
IV_HEX = "0102030405060708090a0b0c0d0e0f10"
SERVICE = "https://ucloud.unipus.cn/portal"
TICKET_FILE = os.path.expanduser("~/workspace/ucampus-tts/.sso_ticket.json")


def aes_encrypt_hex(plaintext: str) -> str:
    data = plaintext.encode("utf-8")
    try:
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import pad

        cipher = AES.new(bytes.fromhex(KEY_HEX), AES.MODE_CBC, bytes.fromhex(IV_HEX))
        return cipher.encrypt(pad(data, AES.block_size)).hex().upper()
    except ImportError:
        pass
    p = subprocess.run(
        ["openssl", "enc", "-aes-128-cbc", "-K", KEY_HEX, "-iv", IV_HEX],
        input=data, capture_output=True, check=True,
    )
    return p.stdout.hex().upper()


def main() -> int:
    phone = os.environ.get("UCAMPUS_PHONE", "")
    password = os.environ.get("UCAMPUS_PASSWORD", "")
    if not phone or not password:
        print("missing credentials in env", file=sys.stderr)
        return 2
    body = {
        "service": SERVICE,
        "username": aes_encrypt_hex(phone),
        "password": aes_encrypt_hex(password),
        "remember": True,
    }
    req = urllib.request.Request(
        SSO_LOGIN_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # HTTP error bodies also carry the JSON
        raw = getattr(e, "read", lambda: b"")()
        try:
            result = json.loads(raw.decode("utf-8"))
        except Exception:
            print("request failed:", e)
            return 1
    print("code:", result.get("code"), "| msg:", result.get("msg"),
          "| error:", result.get("error"))
    if str(result.get("code")) == "0" and isinstance(result.get("rs"), dict):
        with open(TICKET_FILE, "w") as f:
            json.dump(result["rs"], f)
        os.chmod(TICKET_FILE, 0o600)
        print("serviceTicket obtained, length:",
              len(str(result["rs"].get("serviceTicket", ""))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
