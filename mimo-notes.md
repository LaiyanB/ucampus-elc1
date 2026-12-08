# 小米 MiMo TTS 说明（2026-12-08 核实）

官方文档：https://mimo.mi.com/docs/zh-CN/usage-guide/speech-synthesis
（文档抓取于 2026-12-05；价格与额度以控制台为准）

## 调用方式
- Base URL：`https://api.xiaomimimo.com/v1`
- 端点：`POST /v1/chat/completions`（OpenAI 兼容，不是 `/v1/audio/speech`）
- 认证：请求头 `api-key: <MIMO_API_KEY>`（按量 key 以 `sk-` 开头）
- 要合成的文本放在 `role=assistant` 的消息里；`user` 消息可选，用于写语气/风格指令
- 返回 `choices[0].message.audio.data`，base64 音频，解码后保存
- 输出格式：`wav` / `mp3` / `pcm16`（流式须用 `pcm16`；非流式推荐 `wav`）
- 计费：**限时免费**，用量在控制台“账单明细”查看

## 模型（三个）
| 模型 | 用途 | 备注 |
| --- | --- | --- |
| `mimo-v2.5-tts` | 预置精品音色 | 支持唱歌模式；不支持音色设计/复刻 |
| `mimo-v2.5-tts-voicedesign` | 文字描述定制音色 | `user` 消息必填（音色描述）；不支持唱歌/预置/复刻；流式未上线 |
| `mimo-v2.5-tts-voiceclone` | 音频样本复刻任意音色 | 不支持唱歌/预置/音色设计；流式未上线（降级兼容模式） |

## 预置音色列表（`mimo-v2.5-tts`）
| 音色名 | Voice ID | 语言 | 性别 |
| --- | --- | --- | --- |
| MiMo-默认 | `mimo_default` | 中国集群默认冰糖，其他集群默认 Mia | — |
| 冰糖 | 冰糖 | 中文 | 女 |
| 茉莉 | 茉莉 | 中文 | 女 |
| 苏打 | 苏打 | 中文 | **男** |
| 白桦 | 白桦 | 中文 | **男** |
| Mia | Mia | 英文 | 女 |
| Chloe | Chloe | 英文 | 女 |
| Milo | Milo | 英文 | **男** |
| Dean | Dean | 英文 | **男** |

**U 校园英文口语任务推荐男声：`Milo` 或 `Dean`**（英文男声；已用 Milo 实测出音）。
中文任务可用 `苏打` / `白桦`。

## 音色复刻（voiceclone）要求
- 模型：`mimo-v2.5-tts-voiceclone`
- 样本格式：**仅 mp3 或 wav**
- 大小限制：样本转 base64 后的字符串 **不超过 10 MB**
- 传入方式：`audio.voice` 字段填 data URI，格式
  `data:audio/mpeg;base64,<BASE64>`（mp3）或 `data:audio/wav;base64,<BASE64>`（wav）
- 官方文档**未写**样本最短时长要求；实务上建议一段 10–30 秒、清晰无杂音的录音（用户自己读一段英文即可）
- 流式输出暂未上线，用非流式调用

## 本机客户端
脚本：`~/workspace/ucampus-tts/mimo_tts.py`（Python + requests）

```bash
# 预置音色（男声英文 Milo）
MIMO_API_KEY=<your-mimo-api-key> python3 mimo_tts.py "Hello, this is a test." \
    --voice Milo --format wav -o out.wav

# 音色复刻（用自己的录音样本，自动切 voiceclone 模型）
MIMO_API_KEY=<your-mimo-api-key> python3 mimo_tts.py "Hello, this is a test." \
    --sample my-voice.mp3 --format wav -o cloned.wav

# 文字设计音色
MIMO_API_KEY=<your-mimo-api-key> python3 mimo_tts.py "Hello, this is a test." \
    --model mimo-v2.5-tts-voicedesign --style "Give me a young male tone." -o designed.wav

# 风格指令（user 消息）
MIMO_API_KEY=<your-mimo-api-key> python3 mimo_tts.py "Hello, this is a test." \
    --voice Dean --style "Speak slowly and clearly, like a teacher." -o out.wav
```

## Key 管理（重要）
- Key 只从环境变量 `MIMO_API_KEY` 读取；**绝不写进任何文件、不打印、不记日志**。
- 本次实测 key 有效（见下），但 key 未存入任何文件；下次使用前需重新传入环境变量。
- 输出音频默认 24kHz、16-bit、单声道 WAV。

## 实测记录（2026-12-08 02:30 CST）
- 测试句："Hello, this is a test of the MiMo text-to-speech service."
- 模型 `mimo-v2.5-tts`，音色 `Milo`，格式 `wav`
- 结果：**key 有效**，输出 `~/workspace/ucampus-tts/mimo-test.wav`
  - 169,004 字节，WAV（RIFF, PCM 16-bit, mono 24000 Hz），时长 3.52 秒
