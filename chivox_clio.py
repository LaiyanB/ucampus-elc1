#!/usr/bin/env python3
"""驰声 clio 打分客户端（虚拟机复现，WebSocket）。

依据：~/workspace/ucampus-tts/CHIVOX-PROTOCOL-2026-12-08.md §5.3（clio 路）。
流程：连 wss://test-speech.unipus.cn/speech/proxy/wss → 发认证帧 → 发 token 帧
→ 16kHz 单声道 16-bit PCM 按 640 字节一块发二进制帧 → 发 {"stop":true}
→ 等一条最终消息，取 finalResult，按 §4 映射出分。

sig/timestamp 只从环境变量（CHIVOX_SIG / CHIVOX_TIMESTAMP）或命令行传入，
绝不打印、绝不写文件。音频必须是 16kHz 单声道 16-bit WAV（Piper 输出先用
ffmpeg 重采样：ffmpeg -y -i in.wav -ar 16000 -ac 1 -sample_fmt s16 out.wav）。

用法：
    CHIVOX_SIG=... CHIVOX_TIMESTAMP=... python3 chivox_clio.py \
        --text "Hello world." --audio out-16k.wav [--apiName sent.score] [--type 0]
    打印：score / smooth / completed / correctness / audioUrl / uuid / details 条数。
"""
import argparse
import json
import os
import sys
import time
import uuid
import wave

WS_URL = "wss://test-speech.unipus.cn/speech/proxy/wss"
APP_KEY = "162787294610001"
ORIGIN = "https://ucontent.unipus.cn"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

API_NAMES = ["pred.score", "sent.score", "word.score", "sent.choice"]


def read_pcm16(wav_path):
    """读 WAV，校验 16kHz/单声道/16-bit，返回原始 PCM 字节。"""
    with wave.open(wav_path, "rb") as w:
        nch, sw, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        if (nch, sw, rate) != (1, 2, 16000):
            raise ValueError(
                f"音频须为 16kHz 单声道 16-bit，当前为 {nch}ch/{sw*8}bit/{rate}Hz，"
                "请先用 ffmpeg 重采样")
        return w.readframes(w.getnframes())


def map_result(final, qtype=0):
    """按协议 §4 把 clio 的 finalResult 映射成答案对象字段。"""
    r = final.get("result", {}) or {}
    flu = r.get("fluency", {}) or {}
    base = {
        "score": r.get("total"),
        "smooth": flu.get("overall"),
        "completed": r.get("completeness"),
        "correctness": r.get("accuracy"),
        "audioUrl": final.get("url"),
        "uuid": final.get("uuid"),
        "details": r.get("details", []),
        "type": qtype,
    }
    return base


def score_once(sig, timestamp, user_id, ref_text, pcm, api_name="sent.score",
               qtype=0, pacing=0.02, recv_timeout=60):
    import websocket

    ws = websocket.create_connection(
        WS_URL, timeout=15, origin=ORIGIN,
        header=["User-Agent: " + UA])
    try:
        token_id = str(uuid.uuid4())
        ws.send(json.dumps({
            "sdk": {"version": 16777216, "source": 4, "protocol": "websocket"},
            "app": {"applicationId": APP_KEY, "sig": sig, "timestamp": timestamp,
                    "userId": user_id, "alg": "sha1"},
        }))
        ws.send(json.dumps({
            "tokenId": token_id,
            "audio": {"audioType": "wav", "channel": 1,
                      "sampleRate": "16000", "sampleBytes": 2},
            "request": {"apiName": api_name, "transcript": ref_text,
                        "userId": user_id, "sig": sig},
        }))
        for i in range(0, len(pcm), 640):
            ws.send_binary(pcm[i:i + 640])
            if pacing:
                time.sleep(pacing)
        ws.send(json.dumps({"stop": True}))
        ws.settimeout(recv_timeout)
        deadline = time.time() + recv_timeout
        while time.time() < deadline:
            msg = ws.recv()
            if isinstance(msg, bytes):
                continue
            data = json.loads(msg)
            if data.get("code") not in (0, None):
                raise RuntimeError(
                    f"打分失败 code={data.get('code')} msg={data.get('msg')}")
            final = data.get("finalResult")
            if final:
                return map_result(final, qtype), data
        raise TimeoutError("等待最终结果超时")
    finally:
        try:
            ws.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser(description="驰声 clio 打分（虚拟机复现）")
    ap.add_argument("--text", required=True, help="待评分的英文文本（refText）")
    ap.add_argument("--audio", required=True, help="16kHz 单声道 16-bit WAV 文件")
    ap.add_argument("--userId", default="cliotestStudent")
    ap.add_argument("--apiName", default="sent.score", choices=API_NAMES)
    ap.add_argument("--type", type=int, default=0, choices=[0, 1, 2, 3])
    ap.add_argument("--sig", default=os.environ.get("CHIVOX_SIG"))
    ap.add_argument("--timestamp", default=os.environ.get("CHIVOX_TIMESTAMP"))
    ap.add_argument("--pacing", type=float, default=0.02)
    args = ap.parse_args()
    if not args.sig or not args.timestamp:
        print("缺少 sig/timestamp：请设环境变量 CHIVOX_SIG / CHIVOX_TIMESTAMP "
              "或用 --sig/--timestamp 传入（从 ucontent 的 clio sig 接口现取）",
              file=sys.stderr)
        return 2
    pcm = read_pcm16(args.audio)
    print(f"音频 {len(pcm)} 字节，约 {len(pcm) / 32000:.2f} 秒，开始打分…")
    mapped, raw = score_once(args.sig, args.timestamp, args.userId, args.text,
                             pcm, args.apiName, args.type, args.pacing)
    print("score:", mapped["score"], "| smooth:", mapped["smooth"],
          "| completed:", mapped["completed"],
          "| correctness:", mapped["correctness"])
    print("audioUrl:", mapped["audioUrl"])
    print("uuid:", mapped["uuid"])
    print("details 条数:", len(mapped["details"]) if mapped["details"] else 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
