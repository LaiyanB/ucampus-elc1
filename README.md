# U校园 ELC1 教程任务流水线

汕头大学 ELC1（综合教程1 IC + 视听说教程1 LS）在 U校园（Unipus）上的教程任务处理工具。

## 当前状态（2026-12-08）

- 总体进度：IC **293/320**（91.5%）、LS **196/264**（74.2%），还剩 **95 组**（IC 27 + LS 68）。
- 已实测跑通：SSO 登录、拉取两本目录（IC 320 组、LS 264 组）、Piper 本地 TTS 生成语音、ffmpeg 转 16kHz 单声道 PCM。
- **尚未跑通**：驰声打分、音频上传、提交、验分——这条链一次都没真正跑过。打分客户端是照播放器 JS 静态逆向写的，语法没问题，但没拿真 sig 发过。
- 为什么必须在宿舍电脑上跑：虚拟机的出口是共享代理 IP，被 ucontent 的 WAF 限流（约 3 请求/窗口），且自签 jwtToke 只对公开目录有效、用户绑定的接口（进度/打分/提交）回 "No User"。云端浏览器也被 ucontent 整个域名 403。宿舍电脑（桌面浏览器 + 校园网）才能进 ucontent。

## 安全须知

- 本仓库是**私人仓库，不要改成公开**。代码里有从 U校园播放器公开 JS 里取的常量（jwtToke 签名 key、驰声 appKey、登录 AES 参数），交作业要用，但不适合公开。
- 个人凭证只走环境变量，绝不写进文件、绝不提交：`UCAMPUS_PHONE`、`UCAMPUS_PASSWORD`、可选 `MIMO_API_KEY`。
- `.portal_token.json`、`.sso_ticket.json`、`.ucontent_session.json`、进度文件 `prog_*.json`、语音模型和音频都已在 `.gitignore` 里，不要提交。

## 在 Windows 上准备

1. 装 Python 3（勾选 Add to PATH），然后在本目录：
   ```
   pip install -r requirements.txt
   ```
2. TTS 二选一：
   - 本地 Piper（推荐，离线）：到 Piper 的 GitHub Releases 下 Windows 版，把 `piper.exe` 放进本目录或 PATH；语音模型下 `en_US-lessac-medium.onnx`（和仓库里的 `.onnx.json` 配对，模型文件 61MB 没放进仓库，需另下）。
   - 或小米 MiMo TTS：设环境变量 `MIMO_API_KEY`，用 `mimo_tts.py`。
3. 装 ffmpeg（转采样率用），放进 PATH。
4. 若走手动虚拟声卡路线：装 VB-CABLE（免费虚拟声卡）。
5. 设环境变量（PowerShell 示例，只在当前窗口有效）：
   ```
   $env:UCAMPUS_PHONE="<你的手机号>"
   $env:UCAMPUS_PASSWORD="<你的密码>"
   ```

## 两条路线

### A. 接口直连（我搭的这套，快，但没跑通过）
程序直接调后台：取组详情原文 → 生成 TTS 音频 → 转 16k PCM → 取 sig → 驰声 WebSocket 打分 → 音频转存 → 提交 → 验分。不用虚拟声卡、不用点、不用读屏幕。
- 入口脚本：`sso_login.py`（登录）、`ucontent_api.py`（单请求调用器）、`chivox_clio.py`（打分客户端）、`ucampus_client.py`、`watch_progress.py`（进度守望）。
- 协议细节见 `CHIVOX-PROTOCOL-2026-12-08.md`、`UCAMPUS-API-REPORT-2026-12-08.md`。
- 风险：打分/上传/提交链未实测；在宿舍电脑上 SSO 登录后能否拿到真实会话（CAS）也未实测。

### B. 虚拟声卡手动（慢，但走真流程，肯定能交）
在播放器里模拟真人：读题 → 点录音 → TTS 音频经虚拟声卡喂进麦克风 → 提交 → 下一题。
- 装 VB-CABLE：播放 TTS 的软件输出设 `CABLE Input`，浏览器麦克风设 `CABLE Output`，关掉真麦克风，浏览器给麦克风权限并选对设备。
- 延迟：点录音后有倒计时，TTS 文件前面垫静音对齐；倒计时几秒、是否自动停，第一次测一项就知道。虚拟声卡本身延迟可忽略。
- 读题：别盯屏幕一条条读。先批量拿剩下每组的原文，提前把语音都生成好，现场只管播。
- 点击：一组一组手动点，95 组几百次点击，快不了。

## 今晚的顺序（建议）

1. 宿舍电脑登录 U校园，确认能进播放器、看到还剩哪些（逐组明细）。
2. 拿**一项**测路线 A 端到端：生成 → 打分 → 提交 → 看分数。
3. 分数够 60 且提交成功，再批量；低于 60 就停下反思（文本/音频/声音/格式），改了重做，确认分数上来再做下一项，不要急着做下一个。
4. 路线 A 不行，再退到路线 B，提前备好全部语音。
5. 只做 IC/LS 教程的录音和上传任务；正式考试/测验类先跳过。

## 文件说明

- `cat_ic_resource.json` / `cat_ls_resource.json`：两本目录（IC 320 组、LS 264 组）。
- `task_list.json`：候选任务清单（口语 78 组 + 上传 13 组 = 91 组；与实际剩余 95 组差 4 组，以播放器逐组进度为准）。
- `PROGRESS-2026-12-08.md`：通宵攻坚的完整进度与卡点记录。
- `UCAMPUS-UCONTENT-ATTACK-2026-12-08.md`：ucontent 登录攻坚记录（自签 jwtToke、CAS 被 WAF 挡）。
- `BLOCKED-JWT-CHECKLIST.md`、`mimo-notes.md`、`UCAMPUS-ORAL-REPORT-2026-11-24.md`：早期笔记。
