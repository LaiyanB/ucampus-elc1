#!/usr/bin/env python3
"""后台窗口守望者：等 WAF 窗口开时拉取课程进度（只读），存盘后汇报。

用法（后台跑，凭证走环境变量）：
    UCAMPUS_PHONE=<your-phone> UCAMPUS_PASSWORD=<your-password> python3 watch_progress.py
逻辑：
- 从 cat_ic/ls_resource.json 读 6+6 个 unit 的 url。
- 队列按 IC-u1、LS-u1、IC-u2、LS-u2……交错。每取到一个进度响应就存盘
  （prog_<book>_u<n>.json），并看它覆盖了多少 leafs：若一次返回就覆盖
  整本书（leafs 数接近该书 group 总数），则跳过该书剩余 unit。
- 任一请求 403 即停下本轮，睡 1500 秒再续（最多 3 轮）；200 则 5 秒后继续。
- 日志只写状态与数量，不写任何凭证。跑完或 3 轮后退出，由调用方看日志。
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/workspace/ucampus-tts"))
from ucontent_api import make_jwt, BASE  # noqa: E402
# openid 不再每次 SSO 登录取：它已存在 .portal_token.json 且不变，
# 直接读文件即可自签 jwtToke。这样守望者运行时不需要任何凭证，
# 定时任务也能在虚拟机重启后把它拉起来。

OUTDIR = os.path.expanduser("~/workspace/ucampus-tts")
LOG = os.path.join(OUTDIR, "watch_progress.log")
WAIT = 1500
MAX_ROUNDS = 3


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def get_units():
    books = {}
    for book, fn in (("ic", "cat_ic_resource.json"), ("ls", "cat_ls_resource.json")):
        d = json.load(open(os.path.join(OUTDIR, fn)))
        units = [(n.get("name"), n.get("url")) for n in d["rt"]["toc"]
                 if n.get("role") == "unit" and n.get("url")]
        books[book] = units
    return books


def fetch(path, jwt):
    from curl_cffi import requests
    headers = {"X-ANNOTATOR-AUTH-TOKEN": jwt, "uni-client-ver": "12040",
               "Content-Type": "application/json",
               "Accept": "application/json, text/plain, */*"}
    s = requests.Session(impersonate="chrome")
    return s.get(BASE + path, headers=headers, timeout=60)


def main():
    books = get_units()
    for b, us in books.items():
        log(f"{b}: {len(us)} units")
    # 交错队列：IC-u1, LS-u1, IC-u2, LS-u2, ...
    queue = []
    for i in range(max(len(books["ic"]), len(books["ls"]))):
        for b in ("ic", "ls"):
            if i < len(books[b]):
                queue.append((b, i + 1, books[b][i][1]))
    tutorial = {
        "ic": "course-v2%3AUnipus%2Bnsce_3_zh_1%2B20230202",
        "ls": "course-v2%3AUnipus%2Bnsce_3_vls_1%2B20240130",
    }
    total_groups = {"ic": 320, "ls": 264}
    done_books = set()
    jwt = None
    for rnd in range(1, MAX_ROUNDS + 1):
        if rnd > 1:
            log(f"round {rnd}: sleeping {WAIT}s for window")
            time.sleep(WAIT)
        else:
            # 第一轮立刻试，不用先等 25 分钟（重启后时间已经浪费过了）。
            log(f"round {rnd}: trying immediately")
        try:
            _tok = json.load(open(os.path.join(OUTDIR, ".portal_token.json")))
            openid = _tok.get("openId") or _tok.get("openid")
            if not openid:
                raise ValueError("no openId in portal token")
            jwt = make_jwt(openid)
        except Exception as e:
            log(f"openid load failed: {type(e).__name__}")
            continue
        progressed = False
        for book, idx, unit_url in list(queue):
            if book in done_books:
                queue.remove((book, idx, unit_url))
                continue
            out = os.path.join(OUTDIR, f"prog_{book}_u{idx}.json")
            if os.path.exists(out):
                queue.remove((book, idx, unit_url))
                continue
            path = (f"/course/api/v2/course_progress/{tutorial[book]}/"
                    f"{unit_url}/preview/")
            try:
                r = fetch(path, jwt)
            except Exception as e:
                log(f"{book}-u{idx}: request error {type(e).__name__}")
                break
            log(f"{book}-u{idx}: status={r.status_code} len={len(r.text)}")
            if r.status_code == 403:
                break
            if r.status_code != 200:
                break
            # 只存真实进度：正文须是含 rt.leafs/units 的 JSON；"No User" 等
            # 错误正文（rt 为 null）绝不能存盘、绝不能把该 unit 移出队列。
            try:
                _data = json.loads(r.text)
                _rt = _data.get("rt")
                if not isinstance(_rt, dict) or ("leafs" not in _rt and "units" not in _rt):
                    log(f"{book}-u{idx}: bad body (no real progress), not saved")
                    break
            except Exception:
                log(f"{book}-u{idx}: bad body (not JSON), not saved")
                break
            open(out, "w").write(r.text)
            progressed = True
            try:
                rt = json.loads(r.text).get("rt", {})
                nleaf = len(rt.get("leafs", {}))
                nunits = len(rt.get("units", {}))
                log(f"{book}-u{idx}: leafs={nleaf} units_in_resp={nunits}")
                if nleaf >= total_groups[book] - 30:
                    done_books.add(book)
                    log(f"{book}: whole-book coverage, skip remaining units")
            except Exception as e:
                log(f"{book}-u{idx}: parse note {type(e).__name__}")
            queue.remove((book, idx, unit_url))
            time.sleep(5)
        if not queue:
            log("all progress fetched, done")
            return 0
        if not progressed:
            log(f"round {rnd}: no progress (window closed)")
    log("max rounds reached, remaining queue: "
        + ",".join(f"{b}-u{i}" for b, i, _ in queue))
    return 0


if __name__ == "__main__":
    sys.exit(main())
