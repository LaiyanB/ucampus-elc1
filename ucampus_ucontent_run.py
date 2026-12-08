#!/usr/bin/env python3
"""Ucontent one-shot: SSO login (env creds only) -> self-sign jwtToke ->
probe catalog no-token -> if window open, fetch IC+LS catalogs full.
Saves raw JSON to ~/workspace/ucampus-tts/ (durable). Prints status/len only.
No secret is ever printed."""
import base64, hashlib, hmac, json, os, subprocess, sys, time, urllib.parse, urllib.request

SSO_LOGIN_URL = "https://sso.unipus.cn/sso/0.1/sso/cip/login"
KEY_HEX = "8AD70B641C024C7ADA2ECD082EC0334F"
IV_HEX = "0102030405060708090a0b0c0d0e0f10"
EXP_URL = "https://ucontent.unipus.cn/_exp_default/exp.html?courseId=course-v2%3A7510f05d4002ed8%2Bnsce_3_zh_1%2B20230202"
SERVICE = "https://ucontent.unipus.cn:443/cas-auth/login/?next=" + urllib.parse.quote(EXP_URL, safe="")
JWT_KEY = "a824b379f126b8b7aa5e33dee83fb0a05aa7462c"
OUTDIR = os.path.expanduser("~/workspace/ucampus-tts")
sys.path.insert(0, '/home/hatch/.local/lib/python3.12/site-packages')

def aes_encrypt_hex(plaintext):
    data = plaintext.encode("utf-8")
    try:
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import pad
        cipher = AES.new(bytes.fromhex(KEY_HEX), AES.MODE_CBC, bytes.fromhex(IV_HEX))
        return cipher.encrypt(pad(data, AES.block_size)).hex().upper()
    except ImportError:
        pass
    p = subprocess.run(["openssl", "enc", "-aes-128-cbc", "-K", KEY_HEX, "-iv", IV_HEX],
                       input=data, capture_output=True, check=True)
    return p.stdout.hex().upper()

def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def main():
    phone = os.environ.get("UCAMPUS_PHONE", "")
    password = os.environ.get("UCAMPUS_PASSWORD", "")
    if not phone or not password:
        print("missing credentials in env", file=sys.stderr)
        return 2
    body = {"service": SERVICE, "username": aes_encrypt_hex(phone),
            "password": aes_encrypt_hex(password), "remember": True}
    req = urllib.request.Request(SSO_LOGIN_URL, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    print("sso code:", result.get("code"), "| msg:", result.get("msg"))
    rs = result.get("rs") or {}
    openid = rs.get("openid", "")
    print("openid len:", len(openid), "| ticket len:", len(str(rs.get("serviceTicket", ""))))
    if not openid:
        return 1
    header = b64u(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = b64u(json.dumps({"open_id": openid, "name": "", "email": "", "administrator": False,
        "exp": int(time.time() * 1000) + 31536e6, "iss": "c4f772063dcfa98e9c50", "aud": "edx.unipus.cn"},
        separators=(",", ":")).encode())
    sig = b64u(hmac.new(JWT_KEY.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    jwt = f"{header}.{payload}.{sig}"
    print("jwtToke len:", len(jwt))

    from curl_cffi import requests
    base = "https://ucontent.unipus.cn"
    H = {"X-ANNOTATOR-AUTH-TOKEN": jwt, "uni-client-ver": "12040",
         "Content-Type": "application/json", "Accept": "application/json, text/plain, */*"}
    s = requests.Session(impersonate="chrome")
    ic = "course-v2%3AUnipus%2Bnsce_3_zh_1%2B20230202"
    ls = "course-v2%3AUnipus%2Bnsce_3_vls_1%2B20240130"
    r = s.get(base + f"/course/api/course_catalog/{ic}/default/", timeout=30)
    print("[probe no-token] status=", r.status_code, "body=", r.text[:150].replace("\n", " "))
    if r.status_code != 200:
        print("window closed; stopping")
        return 0
    time.sleep(3)
    r1 = s.get(base + f"/course/api/course_catalog/{ic}/default/", headers=H, timeout=30)
    print("[IC catalog] status=", r1.status_code, "len=", len(r1.text))
    if r1.status_code == 200:
        open(os.path.join(OUTDIR, "cat_ic_resource.json"), "w").write(r1.text)
        print("saved cat_ic_resource.json")
    time.sleep(3)
    r2 = s.get(base + f"/course/api/course_catalog/{ls}/default/", headers=H, timeout=30)
    print("[LS catalog] status=", r2.status_code, "len=", len(r2.text))
    if r2.status_code == 200:
        open(os.path.join(OUTDIR, "cat_ls_resource.json"), "w").write(r2.text)
        print("saved cat_ls_resource.json")
    return 0

if __name__ == "__main__":
    sys.exit(main())
