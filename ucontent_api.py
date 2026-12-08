#!/usr/bin/env python3
"""ucontent 只读/写入 API 调用器（虚拟机，curl_cffi Chrome 模拟）。

用法：
    UCAMPUS_PHONE=<your-phone> UCAMPUS_PASSWORD=<your-password> python3 ucontent_api.py <方法> <路径> [输出文件] [请求体JSON文件]
    方法 GET 或 POST；路径如 /course/api/v2/course_progress/<tutorialId>/<unitId>/preview/
    输出文件缺省时只打印状态与长度，不打印正文（避免刷屏）。
    请求体用于 POST（submit 等），从文件读 JSON。

流程：SSO 登录（sso.unipus.cn，不走 WAF）取 openid → 本地自签 jwtToke
（HS256，key 为播放器 JS 硬编码，payload open_id/exp/iss/aud 与 JS 一致）
→ curl_cffi chrome 模拟 + 头 X-ANNOTATOR-AUTH-TOKEN/uni-client-ver/Content-Type
调 ucontent 接口。凭证只走环境变量，绝不打印。
注意 WAF 限流（约 3 请求/窗口，窗口开启不稳定）：本脚本一次只发一个请求，
由调用方控制节奏；403 时只打印状态，不重试。
"""
import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

SSO_LOGIN_URL = "https://sso.unipus.cn/sso/0.1/sso/cip/login"
KEY_HEX = "8AD70B641C024C7ADA2ECD082EC0334F"
IV_HEX = "0102030405060708090a0b0c0d0e0f10"
JWT_KEY = "a824b379f126b8b7aa5e33dee83fb0a05aa7462c"
BASE = "https://ucontent.unipus.cn"
sys.path.insert(0, "/home/hatch/.local/lib/python3.12/site-packages")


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


def get_openid():
    phone = os.environ.get("UCAMPUS_PHONE", "")
    password = os.environ.get("UCAMPUS_PASSWORD", "")
    if not phone or not password:
        print("missing credentials in env", file=sys.stderr)
        sys.exit(2)
    body = {"service": "https://ucloud.unipus.cn/portal",
            "username": aes_encrypt_hex(phone),
            "password": aes_encrypt_hex(password), "remember": True}
    req = urllib.request.Request(
        SSO_LOGIN_URL, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    if str(result.get("code")) != "0":
        print("sso login failed:", result.get("code"), result.get("msg"), file=sys.stderr)
        sys.exit(1)
    return (result.get("rs") or {}).get("openid", "")


def make_jwt(openid):
    header = b64u(json.dumps({"alg": "HS256", "typ": "JWT"},
                             separators=(",", ":")).encode())
    payload = b64u(json.dumps(
        {"open_id": openid, "name": "", "email": "", "administrator": False,
         "exp": int(time.time() * 1000) + 31536e6,
         "iss": "c4f772063dcfa98e9c50", "aud": "edx.unipus.cn"},
        separators=(",", ":")).encode())
    sig = b64u(hmac.new(JWT_KEY.encode(), f"{header}.{payload}".encode(),
                        hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def main():
    if len(sys.argv) < 3:
        print("usage: ucontent_api.py <GET|POST> <path> [outfile] [body_json_file]",
              file=sys.stderr)
        return 2
    method, path = sys.argv[1].upper(), sys.argv[2]
    outfile = sys.argv[3] if len(sys.argv) > 3 else None
    body = None
    if len(sys.argv) > 4:
        body = json.load(open(sys.argv[4]))
    openid = get_openid()
    jwt = make_jwt(openid)
    from curl_cffi import requests
    headers = {"X-ANNOTATOR-AUTH-TOKEN": jwt, "uni-client-ver": "12040",
               "Content-Type": "application/json",
               "Accept": "application/json, text/plain, */*"}
    s = requests.Session(impersonate="chrome")
    if method == "GET":
        r = s.get(BASE + path, headers=headers, timeout=60)
    else:
        r = s.post(BASE + path, headers=headers, json=body, timeout=60)
    print(f"[{method} {path}] status={r.status_code} len={len(r.text)}")
    if outfile:
        open(outfile, "w").write(r.text)
        print("saved", outfile)
    else:
        print(r.text[:600].replace("\n", " "))
    return 0


if __name__ == "__main__":
    sys.exit(main())
