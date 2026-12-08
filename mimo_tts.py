#!/usr/bin/env python3
"""小米 MiMo TTS 客户端（可复用）。

调用方式（OpenAI 兼容端点，官方文档 https://mimo.mi.com/docs/zh-CN/usage-guide/speech-synthesis）：
    POST https://api.xiaomimimo.com/v1/chat/completions
    Header: api-key: <MIMO_API_KEY>
    要合成的文本放在 role=assistant 的消息里；user 消息可选，用于风格指令。
    返回 choices[0].message.audio.data 为 base64 音频。

Key 只从环境变量 MIMO_API_KEY 读取，绝不写进文件、不打印、不记日志。

用法示例：
    # 预置音色（男声英文 Milo）
    MIMO_API_KEY=<your-mimo-api-key> python3 mimo_tts.py "Hello, this is a test." \
        --voice Milo --format wav -o mimo-test.wav
    # 音色复刻（用自己的录音样本）
    MIMO_API_KEY=<your-mimo-api-key> python3 mimo_tts.py "Hello, this is a test." \
        --sample my-voice.mp3 --format wav -o cloned.wav
    # 文字设计音色
    MIMO_API_KEY=<your-mimo-api-key> python3 mimo_tts.py "Hello, this is a test." \
        --model mimo-v2.5-tts-voicedesign --style "Give me a young male tone." -o designed.wav

预置音色（官方列表）：
    中文女声：冰糖、茉莉；中文男声：苏打、白桦
    英文女声：Mia、Chloe；英文男声：Milo、Dean；默认：mimo_default
模型：
    mimo-v2.5-tts（预置音色）、mimo-v2.5-tts-voiceclone（音色复刻）、
    mimo-v2.5-tts-voicedesign（文字设计音色）
计费：限时免费（以控制台账单为准）。
"""

import argparse
import base64
import mimetypes
import os
import sys

import requests

BASE_URL = "https://api.xiaomimimo.com/v1"
ENDPOINT = BASE_URL + "/chat/completions"

MODELS = {
    "preset": "mimo-v2.5-tts",
    "voiceclone": "mimo-v2.5-tts-voiceclone",
    "voicedesign": "mimo-v2.5-tts-voicedesign",
}

MAX_SAMPLE_B64_BYTES = 10 * 1024 * 1024  # 官方：base64 字符串不超过 10 MB


def _fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def build_voice_uri(sample_path):
    """把 mp3/wav 样本转成 data URI：data:{MIME};base64,..."""
    ext = os.path.splitext(sample_path)[1].lower()
    mime = {".mp3": "audio/mpeg", ".wav": "audio/wav"}.get(ext)
    if mime is None:
        _fail("音色复刻样本只支持 mp3 或 wav，当前文件是 %s" % ext)
    with open(sample_path, "rb") as f:
        raw = f.read()
    b64 = base64.b64encode(raw).decode("utf-8")
    if len(b64.encode("utf-8")) > MAX_SAMPLE_B64_BYTES:
        _fail("样本 base64 后超过 10 MB（原文件 %d 字节），请换更短的录音" % len(raw))
    return "data:%s;base64,%s" % (mime, b64)


def synthesize(text, model, voice, fmt, style=None, sample=None, timeout=120):
    api_key = os.environ.get("MIMO_API_KEY")
    if not api_key:
        _fail("未设置环境变量 MIMO_API_KEY")
    messages = []
    if style:
        messages.append({"role": "user", "content": style})
    messages.append({"role": "assistant", "content": text})
    audio = {"format": fmt}
    if sample:
        audio["voice"] = build_voice_uri(sample)
        model = MODELS["voiceclone"]
    elif voice:
        audio["voice"] = voice
    payload = {"model": model, "messages": messages, "audio": audio}
    # 注意：不打印 headers / payload，不让 key 出现在任何输出里
    try:
        resp = requests.post(
            ENDPOINT,
            headers={"api-key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        _fail("请求失败：%s" % type(exc).__name__)
    if resp.status_code != 200:
        _fail("HTTP %d：%s" % (resp.status_code, resp.text[:500]))
    try:
        data = resp.json()
        audio_b64 = data["choices"][0]["message"]["audio"]["data"]
    except (KeyError, IndexError, ValueError):
        _fail("响应里没有音频数据：%s" % resp.text[:300])
    return base64.b64decode(audio_b64)


def main():
    parser = argparse.ArgumentParser(description="小米 MiMo TTS 客户端")
    parser.add_argument("text", help="要合成的文本（英文口语任务建议用英文）")
    parser.add_argument("--model", default=MODELS["preset"],
                        choices=list(MODELS.values()),
                        help="模型，默认 mimo-v2.5-tts（预置音色）")
    parser.add_argument("--voice", default="mimo_default",
                        help="预置音色 ID，如 Milo / Dean / 苏打 / 白桦；默认 mimo_default")
    parser.add_argument("--format", default="wav", choices=["wav", "mp3", "pcm16"],
                        help="输出格式，默认 wav（pcm16 为无文件头的原始 24kHz PCM）")
    parser.add_argument("--style", default=None,
                        help="user 消息：风格/语气指令，如 'speak slowly and clearly'")
    parser.add_argument("--sample", default=None,
                        help="音色复刻样本文件（mp3/wav），给出后自动用 voiceclone 模型")
    parser.add_argument("-o", "--output", default="mimo-test.wav",
                        help="输出音频路径，默认 mimo-test.wav")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    audio_bytes = synthesize(args.text, args.model, args.voice, args.format,
                             style=args.style, sample=args.sample,
                             timeout=args.timeout)
    with open(args.output, "wb") as f:
        f.write(audio_bytes)
    print("OK: wrote %d bytes to %s (model=%s, format=%s)"
          % (len(audio_bytes), args.output, args.model, args.format))


if __name__ == "__main__":
    main()
