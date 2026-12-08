# 驰声 Chivox 打分链路协议分析报告（静态分析，未调任何打分接口）

日期：2026-12-08　分析员：子代理（静态分析）
证据：
- `/tmp/ucampus/player/pc-preview.js`（3,070,440 字节，播放器学习页 JS）
- `/tmp/ucampus/player/expPreview.html`（含 SDK 引用）
- `https://sdk.cloud.chivox.com/chivoxsdk-js/v4.0/load_core.js`（已下载到 `/tmp/ucampus/load_core.js`，4,952 字节，jssdkVersion 4.0.22）
- `https://sdk.cloud.chivox.com/chivoxsdk-js/v4.0/Resources/chivox-min.js`（已下载到 `/tmp/ucampus/chivox-min.js`，145,869 字节，SDK 核心实现）
- 背景报告：`~/workspace/ucampus-tts/UCAMPUS-API-REPORT-2026-12-08.md`（§4）

红线遵守：全程只读 JS 文本 + 下载公开 SDK 文件；没有调任何打分接口，没有提交任何内容，没有猜测协议细节；以下“没确认”均为 JS 文本里找不到依据的点。

## 0. 结论先说

**可行（有条件），协议本身可在虚拟机上用纯 Python 复现。** 两条打分链路都是标准 WebSocket + JSON 文本控制帧 + 原始 PCM 二进制帧，没有自定义加密、没有二进制私有帧格式、没有浏览器专属能力（录音除外，虚拟机直接喂文件即可）。**没有 HTTP 打分路径**，两条路都只能走 WebSocket。

唯一硬前提：**sig + timestamp 必须从 ucontent 域的 sig 接口现取**（sig 是服务端签发的，无法伪造、无法本地算）。sig 接口要 ucontent 登录态（CAS 会话 cookie + `localStorage.jwtToke`），那是另一路在攻坚的工作；本报告只负责协议，不管凭证获取。

另有一点必须先讲清：**播放器里其实有两条打分链路**，由服务端 A/B 分流决定走哪条（见 §1）。报告 §4 描述的是其中一条（官方 Chivox SDK），另一条（自研 clio 代理）此前未被识别。复现时两条都能用，但要分清。

---

## 1. 引擎分流：一次登录只走一条路（服务端 A/B）

登录后播放器调一次分流接口，之后本次会话的全部口语题都走同一引擎：

- `GET /course/api/v3/clio/rate`（同源，标准 ucontent 请求头）→ 返回 JSON `{code, message, data}`，其中 **`data` 是一个 0–100 的数字 = 走 clio 的概率**。
- `Enagines.getCurrentEngine()`：取 `100*Math.random()`，随机数 ≤ clio 概率 → `clio`，否则 `chivox`。分流接口报错或无数据时默认 `chivox`（`e.env.DEFAULT_ENGINE || "chivox"`）。
- 结果存进 redux auth state（`recordEngine`），App 启动时按它挂载组件：`chivox` → `<Chivox>`（官方 SDK），`clio` → `<Clio userId …>`（自研代理）。
- 每次开始录音（`recorderStart` saga）：`v = recordEngine || "chivox"`，`y = H5 录音能力检查`（`getUserMedia` 且 `AudioContext` 且 `Worker` 且 `createMediaStreamSource` 且 `createScriptProcessor` 均可用）；**只有 `v=="clio" && y` 才走 clio，否则走官方 SDK**。

含义：虚拟机复现不需要复刻这次随机抽签——两条链路各自都能独立出分，答案对象归一化后格式一致（见 §4）。复现时任选一条即可；如需“和浏览器同一会话完全一致”，则须先调 rate 接口并复现抽签，但抽签是浏览器内随机的，虚拟机无法保证抽到同一结果——**没确认**服务端是否会把分流结果落库/下发（JS 里只看到前端随机 + 存 redux，未见服务端记录）。

---

## 2. 链路 A：官方 Chivox JS SDK（`chivox.AiPanel`）

### 2.1 SDK 加载

- `expPreview.html` 引入 `https://sdk.cloud.chivox.com/chivoxsdk-js/v4.0/load_core.js`。
- `load_core.js`（`isDebug=false`）只加载：`Resources/jquery/aijquery-1.6.2-min.js` + `Resources/chivox-min.js`（另有 2 个 CSS）。`chivox.host = https://sdk.cloud.chivox.com/chivoxsdk-js/v4.0`（HTTPS 页面）。
- `pc-preview.js` 本身不含 `load_core`/`sdk.cloud` 字样——SDK 是宿主页面加载的全局 `chivox` 对象，播放器只调用它。

### 2.2 AiPanel 初始化参数（pc-preview.js `Chivox` 组件，原文）

```js
{ appKey: "1497413008000011",
  sigurl: "/course/api/chisheng/sig/",
  mode: <PC 上为 chivox.MODE.HTML5>,
  onScore, onRecordIdGenerated, onBeforeRecord, onScoreError,
  onAfterRecord, onBeforeScore, onError, onInitSuccess,
  data: { serverParams: { coreTimeout: 40000 } } }
```

- `mode`：`b.a()===b.b ? HTML5 : FLASH`。模块 308 的 `a/b` 定义没定位到，**没确认**其精确语义；从用法（同一判断也用来决定 Clio 组件是否创建 actions，否则报“不支持h5录音”）推断为 H5 录音能力判断。PC Chrome 上走 HTML5；FLASH 分支在现代浏览器已不可用。
- 录音通过 SDK 自己的隐藏对话框驱动：`aiPanel.setData(t)` 后程序点击 `#__btn_record` 按钮开始录音；停止同理。**这意味着 SDK 路径依赖 DOM（`#aiMediaDialog`、`#__btn_record` 等）和 `getUserMedia`**，在虚拟机上不能直接跑 SDK，必须按 §2.4 把它底层的 WebSocket 协议抽出来自己实现。

### 2.3 sig 获取（SDK 自己取，chivox-min.js `AiRecorderH5.getSig`，原文逻辑）

- 同步 jQuery `getJSON`：`GET <sigurl>?alg=sha1`，即 `GET /course/api/chisheng/sig/?alg=sha1`（相对地址，同源 ucontent 域；SDK 不附加 `X-CSRFTOKEN` 等自定义头，认证靠浏览器自动带的同源 cookie——**没确认**该接口是否还要求 annotator token 头）。
- 响应直接读顶层字段：`{sig, timestamp}`（代码 `b.params.timestamp=a.timestamp; b.params.sig=a.sig`）。
- 有效期：`sigTimeOut: 2400`（秒）。`record()` 时若 `timestamp` 距现在超过 2400 秒则重新取 sig。FLASH 版 `AiRecorderAs.getSig` 同款逻辑。
- sig 的服务端签发规则（签了哪些字段、是否绑定 userId/appKey、是否一次性）**没确认**，JS 里没有。

### 2.4 评分请求参数（pc-preview.js `_class2.start`，原文）

```js
j = ["en.pred.exam", "en.sent.score", "en.word.score", "en.sent.rec"]
u = { coreType: o < j.length ? j[o] : j[0],   // o = 题目类型 0/1/2/3
      refText: 0 === o ? { lm: e } : e,       // type 0 时 refText 是对象 {lm: 文本}，其余为纯文本
      rank: 100, precision: 1,
      userId: "XS201500001",                  // 写死的常量，不是登录用户 id
      attachAudioUrl: 1 }
0 === o && (u.client_params = { ext_subitem_rank4: 0, ext_word_details: 0 })
t.start({ duration: 1000 * i, serverParams: u }, s)   // i = 每题录音秒数（题目配置）
```

附：`recorderStart` saga 里还有一道类型降级：type==1 且词数>15 且（非纯英文或另一计数>20）时把 type 改为 0。`duration` 缺省时 AiPanel 自算：`en.word.score`/`en.sent.score` 为 `2000 + 600×词数` 毫秒。

### 2.5 WebSocket 协议（chivox-min.js `AiRecorderH5`，原文逻辑）

**地址：** `server + "/" + coreType + "?e=0&t=0&version=2"`，其中 `server` 默认 `https:` 页面用 `wss://cloud.chivox.com`、`http:` 页面用 `ws://cloud.chivox.com`。即如 `wss://cloud.chivox.com/en.sent.score?e=0&t=0&version=2`。`?e=0&t=0` 含义**没确认**；若 `res` 参数存在则地址为 `server/coreType/res?...`（播放器未用 `res`，**没确认**其含义）。`back_server` 默认为 null（有备用服务器切换逻辑，但播放器未配置）。

**握手（连接建立后立即发两个 JSON 文本帧，顺序固定）：**

帧 1（认证帧，`createParams(0, c)`）：
```json
{"sdk": {"version": 16777216, "source": 4, "protocol": "websocket"},
 "app": {"applicationId": "<appKey>", "sig": "<sig>", "alg": "sha1",
         "timestamp": "<timestamp>", "userId": "<serverParams.userId>"}}
```

帧 2（token 帧，`createParams(1, c)`）：
```json
{"tokenId": "<32 位大写十六进制，无连字符的 UUID>",
 "audio": {"audioType": "wav", "channel": 1, "sampleBytes": 2, "sampleRate": 16000},
 "request": {<serverParams 全体字段：coreType, refText, rank, precision, userId,
             attachAudioUrl, client_params?, sig, timestamp, duration, playNotifyAudio>}}
```
- `audioType`：`encode=="raw"` 时为 `"wav"`，否则为 `"spx"`（Speex 编码）。播放器用默认 `raw` → `"wav"`。注意 `sampleRate` 在这里是**数字** 16000。
- `tokenId` 由 `createUUID()` 生成：`xxxxxxxxxxxx4xxxyxxxxxxxxxxxxxxx` 模板，大写、无连字符。
- 若 socket 尚未 open，帧 2 先缓存在 `wsBuffer`，open 后在帧 1 之后补发。
- 仅当 `sigTimeOut==-1` 时 token 帧还会带一个 `app` 对象（默认 2400，不带）。

**音频帧（二进制）：**
- 录音器把麦克风音频重采样到 16kHz 单声道 16-bit PCM，每 320 采样点（640 字节，20ms）为一块。
- `sendAudio` 每攒够 **6 块**发一个二进制 WS 消息：`Int16Array(320×6)` 的 buffer，即 **3840 字节 ≈ 120ms**。`spx` 模式下每块 70 字节，同样 6 块一批。
- 结束帧：发送一个**空 `ArrayBuffer(0)`** 二进制消息（`sendAudio(1, …)` 时）。
- 另：录音开始前 SDK 会播一声 ding（`chivox.host + "/assets/audio/ding.mp3"`），与打分无关；另有 `duration` 定时器到时自动停。

**返回（文本 JSON 消息）：**
- 含 `error` 字段 → 停止并报错。
- `eof==0` → 中间分，通过 `onInternalScore` 回调（播放器未使用）。
- `eof==1` → 最终结果，按 `tokenId` 存入 `dictResults[tokenId]`；AiPanel 的 `getScores` 每 100ms 轮询，最多等 `coreTimeout`（播放器 40 秒，SDK 默认 60 秒），然后调 `params.onScore(resultObj, el)`。
- `resultObj` 即该 tokenId 对应的整条服务端消息 JSON，播放器读取的字段（`onScore(e, t)`）：`t.result`（含 `overall / fluency / integrity / pron / accuracy / conf / details`，以及出错时 `result.info.tips`）和 `t.audioUrl`。**`audioUrl` 字段的完整形态（是否带 scheme/后缀）只从播放器用法反推：播放器拼成 `"http://" + t.audioUrl + ".mp3"` 再上传，说明服务端返回的是不带 `http://` 前缀、不带 `.mp3` 后缀的 host+path**——服务端消息里是否还有其它字段**没确认**（只确认了播放器读取的这两个）。
- `result` 缺失 → `onScoreError`（`TIMEOUT` / 服务端 `errID` / `NO_DATA`）。

### 2.6 播放器拿到分后的处理（确认链路完整性）

`onScore` 要求 `t.audioUrl` 存在，否则报“未生成音频”。按题型映射答案对象后，调 `UContentFileUpload.uploadFile("http://"+audioUrl+".mp3", "audio", courseId, "ucontent", "chivox")` → `POST /media/user_resource/fetch`（body `{url, courseid, userid, filetype:"audio"}`）→ 七牛转存得最终 `audioUrl`，随题组提交。答案对象映射见 §4。

---

## 3. 链路 B：自研 clio 代理（`wss://test-speech.unipus.cn`）

这是播放器内嵌的另一套实现（`pc-preview.js` 内联，未经过 Chivox 官方 SDK），与 §2 完全平行。

### 3.1 sig 获取

- `GET /course/api/v3/clio/sig`（同源，`credentials:"same-origin"` + 标准 ucontent 请求头 `X-CSRFTOKEN / X-ANNOTATOR-AUTH-TOKEN / Content-type: application/json / uni-client-ver: 12040`），响应解析器直接返回 `response.json()`，调用方读顶层字段：`{sig, timestamp}`（`getClioSig`：`var t=e.sig, n=e.timestamp; return {code: t&&n?0:1, sig:t, timestamp:n}`）。
- 在 `Clio` 组件挂载时取一次（经 `getRecordSigFromService` saga）；**没看到过期刷新逻辑**，sig 有效期**没确认**。

### 3.2 初始化参数（`initRecordSOE`，原文）

```js
{ sig, timestamp,
  appKey: "162787294610001",              // 注意：与 SDK 路径的 1497413008000011 不同
  userId: <登录用户 userId> || "cliotestStudent",
  needWavView: false, needEvaluating: false,
  useMp3: !!window.lamejs, ... }
```

### 3.3 WebSocket 协议（内联 `DataServer` 类，原文逻辑）

**地址（写死）：** `wss://test-speech.unipus.cn/speech/proxy/wss`（无 query 参数）。

**握手（open 后立即发两个 JSON 文本帧，顺序固定）：**

帧 1（认证帧）：
```json
{"sdk": {"version": 16777216, "source": 4, "protocol": "websocket"},
 "app": {"applicationId": "<appKey 即 162787294610001>", "sig": "<sig>",
         "timestamp": "<timestamp>", "userId": "<userId>", "alg": "sha1"}}
```

帧 2（token 帧）：
```json
{"tokenId": "<标准 UUID v4，带连字符>",
 "audio": {"audioType": "<useMp3 ? 'mp3' : 'wav'>", "channel": 1,
           "sampleRate": "16000", "sampleBytes": 2},
 "request": {"apiName": "<coreType[type] || 'sent.score'>",
             "transcript": "<refText 纯文本>", "userId": "<userId>", "sig": "<sig>"}}
```
- `coreType = ["pred.score", "sent.score", "word.score", "sent.choice"]`（注意与 SDK 的 `en.*` 命名不同；index 3 是 `sent.choice` 而非 `sent.rec`）。
- 注意：此处 `sampleRate` 是**字符串** `"16000"`，与 SDK 路径的数字 16000 不同——照原样发。
- `tokenId` 用标准 `uuid.v4()`（带连字符），与 SDK 的 32 位无连字符格式不同。
- `refText` 在 clio 路径是纯文本传入，**没看到** SDK 路径 type 0 那种 `{lm: 文本}` 包装。

**音频帧（二进制）：**
- 同样 16kHz 单声道 16-bit PCM，每 320 采样点一块；录音器回调 `onDataUpdate` 收到一块就 `connectLine.emit(e.buffer)` → 进 FIFO 缓存（`unshift` 入队 + `pop` 出队）→ `socket.send(二进制 ArrayBuffer)`。即**每帧 640 字节（20ms），逐块发，不攒批**（与 SDK 的 6 块一批不同）。`useMp3` 时发 lamejs 编码后的 mp3 字节。
- 只有 socket 处于 `connectedstate` 才发，否则只告警不发（帧会积压在缓存里）。

**结束帧（文本 JSON）：** `{"stop": true}`。发送逻辑：先 `unshift` 进缓存；若当时缓存长度 >1，启动 50ms 间隔定时器（`timer_2`）逐条排空，否则立即发。`sendData` 弹出该帧后若解析出 `stop` 则状态机转入 `endconnectstate`。

**返回（文本 JSON 消息）：**
- `onMessage` **只在状态为 `endconnectstate` 时才处理消息**，其余状态的消息直接忽略（即服务端只在收到 stop 后回一条最终消息；或中途消息被丢弃——JS 文本只能确认“中途不处理”）。
- 最终消息形状（播放器解析代码原文）：
```json
{"code": 0, "msg": "...",
 "finalResult": {"uuid": "<与 tokenId 对应>", "url": "<音频地址>",
   "result": {"fluency": {"overall": ...}, "completeness": ...,
              "accuracy": ..., "total": ..., "details": [...], "info": {"tips": "..."}}}}
```
- `code` 非 0 → 报错（`{type:"socket", status:code, message:msg}`）；`code` 为 0/缺失 → 调 `endCallBack(0, 原始消息字符串)`，清掉 `timer_2`，关闭 socket。
- `endCallBack` 按 `finalResult.uuid` 找到挂起的 `onScore` 回调并把**原始消息字符串**交给它；播放器侧再 `JSON.parse`。
- **没有中间分、没有结果等待超时**（`timer_2` 只是发缓存的排空定时器，不是等结果的超时；等结果超时的逻辑在 JS 里没看到，**没确认**）。
- 字段名与 SDK 路径不同：总分叫 `total`（不是 `overall`），完整度叫 `completeness`（不是 `integrity`），流利度取 `fluency.overall`，没有 `pron` 字段。`url` 在播放器里直接当 `audioUrl` 用（**没确认**是否自带 scheme/后缀，代码里不再拼接）。

**断线重连：** WS `error` → `reconnectNumber++`；未达 `maxReconnect=10` 时 300ms 后重新 `connect()`（重建 socket，open 后重发两帧，生成新 uuid）；达到 10 次 → 报错 `socket 30001 "websocket 链接失败"`。

---

## 4. 两条链路的答案对象归一化（提交时用的形状，pc-preview.js 原文）

SDK 路径（`t` 为服务端消息，`n = t.result`，`r` 为七牛转存后的最终 audioUrl）：
- type 0：`{score: n.overall, smooth: n.fluency, completed: n.integrity, correctness: n.pron, audioUrl: r, details: [...n.details], type: 0}`
- type 1：`{score: n.overall, smooth: n.fluency.overall, completed: n.integrity, correctness: n.accuracy, audioUrl: r, details: [...n.details], type: 1}`
- type 2/3：`{score: n.conf, audioUrl: r, type: 3}`

clio 路径（`a = finalResult.result`，`s = finalResult.url`，`u = finalResult.uuid`）：
- type 0：`{score: a.total, smooth: a.fluency.overall, completed: a.completeness, correctness: a.accuracy, audioUrl: s, uuid: u, details: [...a.details], type: 0}`
- type 1：同上，`type: 1`
- type 2/3：`{score: a.total, audioUrl: s, smooth: a.fluency.overall, completed: a.completeness, correctness: a.accuracy, uuid: u, type: r||3}`

---

## 5. 可行性结论：可行（有条件）

### 5.1 能复现的理由（全部有 JS 文本依据）

1. **传输层是标准 WebSocket**，无自定义加密、无私有二进制帧。Python `websocket-client`（或 `websockets`）可直连；握手帧是普通 JSON 文本，音频帧是原始 PCM 二进制。
2. **音频格式简单**：16kHz 单声道 16-bit 小端 PCM。任意来源音频（包括 TTS 输出，如 22050Hz）只需重采样到 16000Hz 即可喂入；不需要浏览器录音。
3. **认证只有 sig**：除 appKey/sig/timestamp/userId 四个帧内字段外，无其它认证（无 cookie、无自定义 WS 头——浏览器 WS 握手本就发不了自定义头）。`alg` 固定 `"sha1"`。
4. **结果是明文 JSON**，字段名、解析逻辑、错误分支都在 JS 里写死了。
5. **两条路都不依赖浏览器 DOM**（SDK 的 DOM 依赖只在录音按钮/对话框层，协议层在 `chivox-min.js` 的 `AiRecorderH5` 里是纯 WS 逻辑；clio 路径更是内联的纯 WS 客户端）。

### 5.2 前提条件（缺一不可）

| # | 前提 | 说明 |
|---|------|------|
| 1 | **有效的 sig + timestamp** | 从 ucontent 取：SDK 路 `GET /course/api/chisheng/sig/?alg=sha1`；clio 路 `GET /course/api/v3/clio/sig`。都要 ucontent 登录态（CAS 会话 cookie + `jwtToke`），即报告 §7 的卡点，**依赖另一路攻坚**。没有有效 sig，任何打分调用都发不出去（也不许猜/伪造）。 |
| 2 | **选定一条链路** | 建议先复现 **clio 路**：帧格式更简单（640B 逐块发、单条最终消息、无需处理 eof 中间分、无需轮询 getScores），且代理在 unipus 自己的域。SDK 路（直连 `wss://cloud.chivox.com`）作为备选。两条路出的分都能提交，只是答案对象字段映射不同（§4）。 |
| 3 | **16kHz 单声道 16-bit LE PCM 音频文件** | 现成音频须重采样到 16000Hz；每块 320 采样点。 |
| 4 | **userId 与 appKey 按原样填** | SDK 路：appKey `1497413008000011`，userId 写死 `"XS201500001"`；clio 路：appKey `162787294610001`，userId 用登录用户 id（未知时代码 fallback 为 `"cliotestStudent"`）。sig 是否绑定特定 userId **没确认**，实测时若报错先核对这一项。 |

### 5.3 建议的虚拟机客户端调用格式（clio 路，精确到帧）

```
1. WS 连接：wss://test-speech.unipus.cn/speech/proxy/wss
2. open 后发文本帧 1：
   {"sdk":{"version":16777216,"source":4,"protocol":"websocket"},
    "app":{"applicationId":"162787294610001","sig":"<sig>","timestamp":"<timestamp>",
           "userId":"<userId>","alg":"sha1"}}
3. 发文本帧 2：
   {"tokenId":"<uuid v4 带连字符>",
    "audio":{"audioType":"wav","channel":1,"sampleRate":"16000","sampleBytes":2},
    "request":{"apiName":"sent.score","transcript":"<待评分的英文文本>",
               "userId":"<userId>","sig":"<sig>"}}
   （apiName 按题型从 ["pred.score","sent.score","word.score","sent.choice"] 取）
4. 音频：16kHz/mono/16-bit LE PCM，按 640 字节（320 采样点）一块，依次以二进制消息发送；
   块之间不需要刻意延时（浏览器是边录边发；虚拟机可按 20ms/块 pacing，或直接连续发——
   连续发是否被接受没确认，建议先按 20ms pacing）
5. 发完发文本帧 {"stop":true}
6. 等一条文本消息，JSON 解析：code 非 0 → 报错；否则取 finalResult，
   按 §4 映射出 score/smooth/completed/correctness/audioUrl/details/uuid
7. （如需提交）audioUrl 按 SDK 路的办法走 POST /media/user_resource/fetch + 七牛转存；
   clio 的 url 是否可直接提交没确认
```

SDK 路的对应格式（备选）：地址 `wss://cloud.chivox.com/<en.* coreType>?e=0&t=0&version=2`；帧 1 同上（appKey `1497413008000011`，userId `"XS201500001"`）；帧 2 的 `request` 为整个 serverParams 对象（含 `sig/timestamp/duration/playNotifyAudio`，`audio.sampleRate` 为数字 16000）；音频每 6 块（3840 字节）发一个二进制消息；结束发空 `ArrayBuffer(0)`；收消息时 `eof==0` 忽略、`eof==1` 取 `result` + `audioUrl`（`audioUrl` 须拼成 `"http://"+audioUrl+".mp3"` 再走转存）。

### 5.4 没有 HTTP 打分路径

- 两条链路都只有 WebSocket 打分。SDK 里另有 `http://cloud.chivox.com/tts`（TTS 合成，与打分无关）和 `https://log.cloud.chivox.com/bus`（埋点日志），均非打分接口。
- SDK 的 `testWebSocket` 只做连通性探测（连 `server + "/en.sent.score"`，open 即关），不打分。
- 播放器 JS 里没有其它打分调用点。

### 5.5 实测时待验证的风险点（有有效 sig 之后才能验证，现在一律没确认）

1. WS 握手是否校验 `Origin` / `User-Agent` / TLS 指纹（浏览器会自动带 Origin；Python 客户端默认不带或可自带——服务端是否校验未知）。
2. sig 是否绑定 userId / 是否一次性 / 精确有效期（SDK 侧称 2400 秒；clio 侧未知）。
3. clio 代理是否要求 WS 握手带 ucontent 域 cookie（浏览器 WS 会自动带同源 cookie；Python 须手动带——但 JS 里 WS 构造时未传任何凭证，除 sig 外无其它认证字段）。
4. 音频连续快发 vs 20ms pacing 是否影响打分；空帧结束（SDK）/ `{"stop":true}`（clio）后服务端多久回最终消息。
5. `?e=0&t=0&version=2`、`res`、`back_server` 的语义（不影响基本调用）。
6. 实际返回的完整 JSON 字段（只确认了播放器读取的字段；其余字段以实测为准）。
7. 分流抽签：虚拟机若想与浏览器同一会话走同一引擎，须先调 rate 接口并复现随机选择；但浏览器那次的随机结果无法从虚拟机复现——实际复现时直接任选一条链路即可，分不依赖抽签。

### 5.6  bundle 里还存在的两条非生产路径（注明，避免混淆）

- `UContentChiVOX / UCChiVoxPlugin`：Cordova 插件路径（`my_media.startRecord`），移动端 App 用，PC Web 不走。
- 同一工具模块里的 mock 版 `ChiVOXService`：`stop()` 直接返回固定 `{score:60, smooth:60, completed:60, correctness:0, audioUrl:"http://course.media.unipus.cn/edx/users/test/1/audio/6eee7c70f7c31a989fca026978faa9a64b41ce4e.mp3"}`，疑似访客预览模式用；挂载入口**没确认**，PC 正式录音走 §1 的 saga 分支，不走它。

---

## 6. 下一步精确要做的事（按顺序）

1. **等 ucontent 登录态攻坚结果**：拿到 CAS 会话 cookie + `localStorage.jwtToke`（另一路的工作）。
2. 用该登录态调 `GET /course/api/v3/clio/rate` 看当前 clio 概率（可选；直接选 clio 路可跳过），再调 `GET /course/api/v3/clio/sig` 取 `{sig, timestamp}`（只读，不打分）。
3. 按 §5.3 写 Python WS 客户端（`websocket-client`），喂一段已知文本的短录音（16kHz/mono/16-bit PCM，先用 2–3 秒测试），发帧 → 收 `finalResult` → 按 §4 映射出分，核对字段。
4. 若 clio 路受阻（如 Origin/cookie 校验），切 SDK 路按 §5.3 备选格式重试。
5. 出分验证通过后，再处理 `audioUrl` 转存（`POST /media/user_resource/fetch` + 七牛）与题组提交——那是提交链路，不属于本次打分复现任务，需另行授权。

## 7. 没确认事项汇总

- 模块 308 的 `a/b`（HTML5/FLASH 判断）的精确定义。
- sig 的签发规则（绑定字段、是否一次性、clio sig 有效期）。
- `?e=0&t=0&version=2`、`res`、`back_server` 的语义。
- WS 握手是否校验 Origin/UA/TLS 指纹；clio 代理是否要求握手带 cookie。
- 服务端返回消息的完整字段（只确认了播放器读取的字段）。
- 分流抽签结果服务端是否落库。
- mock 版 `ChiVOXService` 的挂载入口。
- 音频快发 vs 20ms pacing 是否影响打分；clio 路等结果有无超时。
- clio 的 `url` 是否可直接当提交用 audioUrl（SDK 路的须拼 `http://` + `.mp3` 再转存）。
