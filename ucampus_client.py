#!/usr/bin/env python3
"""U校园 ELC1 口语任务 — API 提交脚手架（只做准备，不登录、不提交）.

依据：~/workspace/ucampus-tts/UCAMPUS-ORAL-REPORT-2026-11-24.md（2026-11-24 调查报告）
已核实于报告的事实（前端 JS 实测）：
  - 门户前端：https://ucloud.unipus.cn/portal（U校园AI版5.0，SPA）
  - API 真正地址：https://uai.unipus.cn（production 配置 API_URL）
  - SSO：https://sso.unipus.cn
  - Token 在浏览器 localStorage，key 为 PORTAL_STATE_PERSISTENT，
    内含 tokenInfo.jwt 与 refresh token rt
  - 换 JWT：GET https://sso.unipus.cn/sso/serviceTicket/validate（带 serviceTicket）
  - 续期：POST https://sso.unipus.cn/sso/4.0/sso/refresh_jwt（用 rt；请求体字段待核实）
  - 文件上传走腾讯云 COS：/api/portalconfig/v1/cos/tmp-credential 取临时凭证

未核实、不得编造的部分（见文末 BLOCKED 清单）：
  - 课程播放器里的任务列表接口、录音上传接口：报告明确说“播放器不在门户
    main.js 里”，须拿到 JWT 后再抓播放器 JS 才能确定。本文件里对应方法
    均为显式占位（raise NotImplementedError），绝不凭空编一个路径去调。

凭证规则：
  - JWT / rt / openId 只从环境变量（UCAMPUS_JWT、UCAMPUS_RT、UCAMPUS_OPENID）
    或调用参数传入；本文件不含任何凭证、手机号、密码。
  - 本文件本身不发起任何需要凭证的请求；联网验证须等 JWT 到手后另行实测。

用法：
  UCAMPUS_JWT=<jwt> python3 ucampus_client.py --check
      只读核对：GET /api/account/user/info 与 /api/cmgt/course/my/bookshelf，
      打印返回状态与关键字段，不做任何写入。
  python3 ucampus_client.py --synth-test "Hello world"
      本地 Piper 合成测试（不联网），输出 wav 到 /tmp。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request
import urllib.error

API_BASE = "https://uai.unipus.cn"
SSO_BASE = "https://sso.unipus.cn"
PORTAL_ORIGIN = "https://ucloud.unipus.cn"

# Piper TTS（2026-12-08 复测可用：piper 1.2.0，lessac 女声，22050Hz 单声道 16bit）
PIPER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "piper")
PIPER_BIN = os.path.join(PIPER_DIR, "piper")
PIPER_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "en_US-lessac-medium.onnx")

# 报告中已确认的接口（门户 main.js / production 配置实测）
EP_USER_INFO = "/api/account/user/info"            # GET，Authorization: Bearer <jwt>
EP_BOOKSHELF = "/api/cmgt/course/my/bookshelf"    # GET，Authorization: Bearer <jwt>
EP_COS_TMP_CRED = "/api/portalconfig/v1/cos/tmp-credential"  # GET，取 COS 临时凭证


class UcampusError(Exception):
    """U校园 API 调用失败（HTTP 错误或业务码异常时抛出）。"""


class UcampusClient:
    """只读核对 + 提交准备的最小客户端。JWT 由外部注入。"""

    def __init__(self, jwt=None, refresh_token=None, open_id=None,
                 api_base=API_BASE, sso_base=SSO_BASE):
        self.jwt = jwt or os.environ.get("UCAMPUS_JWT")
        self.refresh_token = refresh_token or os.environ.get("UCAMPUS_RT")
        self.open_id = open_id or os.environ.get("UCAMPUS_OPENID")
        self.api_base = api_base.rstrip("/")
        self.sso_base = sso_base.rstrip("/")

    # -- 通用请求 ---------------------------------------------------------
    def _request(self, method, url, body=None, headers=None, timeout=30):
        req_headers = {"Content-Type": "application/json"}
        if self.jwt:
            req_headers["Authorization"] = "Bearer " + self.jwt
        if headers:
            req_headers.update(headers)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            raise UcampusError(
                f"{method} {url} -> HTTP {e.code}: {e.read()[:500]!r}") from e
        except urllib.error.URLError as e:
            raise UcampusError(f"{method} {url} -> URLError: {e}") from e
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {"_raw": raw}

    def _api(self, method, path, body=None):
        return self._request(method, self.api_base + path, body=body)

    def require_jwt(self):
        if not self.jwt:
            raise UcampusError(
                "没有 JWT：请设置环境变量 UCAMPUS_JWT 或把 jwt 传给 UcampusClient。"
                "JWT 在浏览器 localStorage 的 PORTAL_STATE_PERSISTENT 里（tokenInfo.jwt），"
                "另有浏览器任务正在取，不要在这里编造或硬编码。")

    # -- 报告已确认的只读接口 ---------------------------------------------
    def get_user_info(self):
        """GET /api/account/user/info —— 返回用户信息/学校绑定状态。

        用途：验证“U校园认证”那道墙是否挡 API（报告 §2 未验证问题）。
        """
        self.require_jwt()
        return self._api("GET", EP_USER_INFO)

    def get_bookshelf(self):
        """GET /api/cmgt/course/my/bookshelf —— 拿两本书（IC/LS）与进度。

        用途：核对 IC/LS 进度是否还是 2026-11-23 的 293/320、196/264。
        """
        self.require_jwt()
        return self._api("GET", EP_BOOKSHELF)

    def get_cos_tmp_credential(self):
        """GET /api/portalconfig/v1/cos/tmp-credential —— COS 临时凭证。

        用途：录音/文件先传腾讯云 COS，再把文件 key 交给任务接口。
        具体上传字段（bucket/region/tmpSecretId/tmpSecretKey/sessionToken）
        以实测返回为准，不在此处预设。
        """
        self.require_jwt()
        return self._api("GET", EP_COS_TMP_CRED)

    # -- SSO 续期（接口地址已确认，请求体字段待核实）----------------------
    def refresh_jwt(self):
        """POST /sso/4.0/sso/refresh_jwt —— 用 rt 续期 JWT。

        TODO（拿到 JWT 后核实）：请求体字段名未在报告中确认。
        候选形态（须对照 usso.min.js 或实测流量二选一后才能定）：
          (a) {"rt": "<refresh_token>"}，或 (b) {"refreshToken": "<rt>"}。
        在字段确认前本方法不发送任何请求，直接抛错，防止拿猜测的字段去调
        认证接口。确认后把 _REFRESH_BODY 填实并删掉本段 TODO。
        """
        raise NotImplementedError(
            "refresh_jwt 请求体字段未确认：报告只确认了接口地址 "
            "POST /sso/4.0/sso/refresh_jwt 与 rt 的存在，未确认字段名。"
            "请对照 https://birdflock.unipus.cn/rel/fe/usso/1.12.1/usso.min.js "
            "或实测登录流量确认后，再实现本方法。")

    # -- 任务列表 / 录音上传（未确认，占位，绝不编造）---------------------
    def list_tasks(self, book_id=None, unit_id=None):
        """任务列表接口 —— 占位。

        报告原话：播放器不在门户 main.js 里，须拿到 JWT 后再抓课程播放器 JS
        才能确定任务列表接口。不要编造路径。本方法待发现后实现。
        发现方法：见 discover_player_endpoints()。
        """
        raise NotImplementedError(
            "任务列表接口未确认：须拿到 JWT 后抓课程播放器 JS，从中提取真实接口"
            "路径后再实现。不要凭空编造。")

    def submit_recording(self, task, wav_path):
        """录音提交接口 —— 占位。

        报告原话：录音上传的具体接口须抓播放器 JS 确定；文件先走 COS，
        再把文件 key 交给任务接口。不要编造路径或字段。
        """
        raise NotImplementedError(
            "录音上传接口未确认：须先发现任务列表接口与播放器 JS 中的上传"
            "接口（含 COS key 的提交字段），再实现。不要凭空编造。")

    # -- 播放器 JS 发现辅助（只读抓取，不调凭证接口）----------------------
    @staticmethod
    def discover_player_endpoints(js_text):
        """从课程播放器 JS 文本中提取候选 API 路径（发现辅助，不作断言）。

        用法：拿到 JWT、进书打开课程播放器后，把播放器 JS 的 URL 或文本
        交给本函数；返回其中出现的所有 /api/... 候选路径（去重、排序），
        再人工逐条对照确认哪条是任务列表、哪条是录音上传。
        本函数不发起任何请求，只做文本提取。
        """
        found = re.findall(r'["\'`](/(?:api|v\d)/[A-Za-z0-9\-_./{}]+)["\'`]', js_text)
        return sorted(set(found))


# -- 本地 Piper TTS（已验证可用，无需凭证）----------------------------------
def synth_piper(text, out_wav, model=PIPER_MODEL, sentence_silence=0.3):
    """用本地 Piper 合成英文文本 -> WAV（22050Hz 单声道 16bit PCM）。

    2026-12-08 复测：30 词句约 4.6 秒音频，正常出声。
    注意：默认音色 en_US-lessac-medium 是女声；用户是男生，如介意可换
    en_US-ryan-medium 或 en_US-arctic-medium（rhasspy/piper-voices，
    需另行下载，本目录暂无）。
    """
    if not os.path.exists(PIPER_BIN):
        raise FileNotFoundError(f"Piper 二进制缺失：{PIPER_BIN}")
    if not os.path.exists(model):
        raise FileNotFoundError(f"Piper 语音模型缺失：{model}")
    proc = subprocess.run(
        [PIPER_BIN, "-m", model, "-f", out_wav,
         "--sentence-silence", str(sentence_silence), "-q"],
        input=text.encode("utf-8"), capture_output=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"Piper 合成失败 rc={proc.returncode}: "
                           f"{proc.stderr.decode('utf-8', 'replace')[:500]}")
    return out_wav


def _main(argv):
    if "--synth-test" in argv:
        idx = argv.index("--synth-test")
        text = argv[idx + 1] if idx + 1 < len(argv) else "Hello world."
        out = "/tmp/piper-synth-test.wav"
        synth_piper(text, out)
        print(f"Piper 合成完成：{out}（{os.path.getsize(out)} bytes）")
        return 0
    if "--check" in argv:
        client = UcampusClient()
        client.require_jwt()
        print("== GET /api/account/user/info ==")
        print(json.dumps(client.get_user_info(), ensure_ascii=False, indent=2)[:2000])
        print("== GET /api/cmgt/course/my/bookshelf ==")
        print(json.dumps(client.get_bookshelf(), ensure_ascii=False, indent=2)[:2000])
        return 0
    print(__doc__)
    print("用法：--check（只读核对，需 UCAMPUS_JWT）| --synth-test [文本]（本地 Piper 测试）")
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
