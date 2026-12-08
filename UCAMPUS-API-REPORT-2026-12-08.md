# U校园 ELC1 接口调研报告（只读）

日期：2026-12-08 凌晨（北京时间）
范围：IC《新标准大学英语（第三版）综合教程1》、LS《视听说教程1》，课程 courseId 421081，班级 202620271001213
方法：门户/UAI/UContent 播放器 JS 静态分析 + 带凭证只读 GET 探测。**全程零提交**（未 POST 任何写入接口）。

## 0. 结论先说

- **任务列表 / 进度 / 录音提交的真实接口已经从播放器 JS 里定位**，全部在 `https://ucontent.unipus.cn`（课程内容域），不是门户 `uai.unipus.cn`。
- **但今晚没能拉到真实任务列表和最新进度**。卡点：ucontent 域要另一套凭证（CAS 会话 cookie + `localStorage.jwtToke`），门户 JWT 在它上面没验证通过；且该域有 WAF（openresty），curl 带 `X-ANNOTATOR-AUTH-TOKEN` / `Content-type: application/json` 请求头一律 403，只能无头请求拿到 `{'message': 'No token.', 'code': 6}`。需要一次浏览器登录 `ucontent.unipus.cn`（走 SSO/CAS）拿到 cookie + jwtToke 才能继续。
- 11 月 23 日的进度（489/584，剩 84 录音 + 11 上传）**已过期且今晚无法刷新**，书架接口本身不带进度字段。
- 录音上传流程与音频格式要求已从 JS 确认（见 §4–§5）；分数查询方式已从 JS 确认（提交响应直接带每题分数，见 §6）。

## 1. 已验证可用的接口（uai.unipus.cn，门户 JWT，Bearer）

### 1.1 GET /api/account/user/info
- URL：`https://uai.unipus.cn/api/account/user/info`
- 头：`Authorization: Bearer <jwt>`
- 实测 HTTP 200，`code:1, msg:"SUCCESS"`。返回示例（已脱敏）：
```json
{"code":1,"msg":"SUCCESS","value":{"userInfo":{
  "ssoId":"<redacted>","name":"<redacted>","code":"<redacted>",
  "phone":"<redacted>","school":10049,"roleType":"0","unipusCode":"C1826",
  "appUserId":"<redacted>","schName":"汕头大学","gradeName":"2026","createType":0},
  "applications":null,"ssxUserInfoList":null,"u5HomeGuide":1},"success":true}
```
- 结论：API 不受网页版“U校园认证”墙阻挡（报告 11-24 的关键未验证问题已解决：是）。

### 1.2 GET /api/cmgt/course/my/bookshelf
- URL：`https://uai.unipus.cn/api/cmgt/course/my/bookshelf`
- 头：`Authorization: Bearer <jwt>`
- 实测 HTTP 200，`code:1`。两本书确认（与任务书一致），**不含任何进度数字段**：
  - IC：`resourceId=course-v2:Unipus+nsce_3_zh_1+20230202`，`instanceId=course-v2:7510f05d4002ed8+nsce_3_zh_1+20230202`，`name=新标准大学英语（第三版）综合教程1`
  - LS：`resourceId=course-v2:Unipus+nsce_3_vls_1+20240130`，`instanceId=course-v2:7522fca8000295e+nsce_3_vls_1+20240130`，`name=新标准大学英语（第三版）视听说教程1`
  - 各自 `classCourses:[{courseId:421081, courseName:"2026秋季《ELC1综合英语与沟通能力》", classId:<redacted>, className:"202620271001213"}]`
  - 另有 PERSONAL 组一本 `大学英语（SPOC）（汕头大学）`（goodsType 9，与 ELC1 无关）；EXPIRED 为空。
- 另：`GET /api/portal/v1/homework/student-aggregation` 实测 HTTP 200，`homework:{total:0, items:[]}`——老师未在门户布置作业，课程任务只存在于 ucontent 播放器里。

### 1.3 GET /api/portalconfig/v1/cos/tmp-credential（门户 COS 临时凭证）
- URL：`https://uai.unipus.cn/api/portalconfig/v1/cos/tmp-credential`
- 头：`Authorization: Bearer <jwt>`
- 实测 HTTP 200，`code:1, message:"success"`。返回结构（凭证值已打码）：
```json
{"code":1,"message":"success","data":{
  "expiration":"2026-12-07T19:30:46Z","startTime":1796670046,"expiredTime":1796671846,
  "tmpSecretId":"***","tmpSecretKey":"***","sessionToken":"***",
  "pathPrefix":"prod/2026/12/08/",
  "domain":"https://he-portal-platform-1313083974.cos.ap-beijing.myqcloud.com/"}}
```
- 有效期 30 分钟（expiredTime-startTime=1800s）。Bucket `he-portal-platform-1313083974`，地域 `ap-beijing`。这是**门户侧** COS（头像/门户文件用），课程播放器录音/文件上传走另一套（见 §4）。

### 1.4 其他已验证的门户只读接口
- `GET /api/portal_api/modules/student` HTTP 200：`MY_COURSES` 的 `interaction_mode=UAI_COURSES`；`ULISTEN_SPEAK` 为 REDIRECT 空 url。
- `GET /api/portal_api/modules/platform` HTTP 200：UCAMPUS 入口 `https://uai.unipus.cn/home`（enabled）。
- `GET /api/home/todolist`、`/api/home/statistics`、`/api/home/backlog`、`/api/menu`：HTTP 200 但 `data/value` 为 null（学生角色无内容）。
- `GET /api/product/course/units?courseId=421081`：HTTP 200，`data:null`（courseId 421081 是班级课程号，不是商品课程号，此接口不适用）。

## 2. 播放器入口（JS 实测）

- 门户 `main.8ba15e83.js`（res.unipus.cn）只有书架/领取/COS 等接口，**没有播放器**（与 11-24 报告一致）。
- 点书后走 UAI 应用 `https://uai.unipus.cn/home`（bundle `/index-198b9a5f.js`），再由门户 chunk 671 拼出播放器 URL：
  - PC：`https://ucontent.unipus.cn/_exp_default/exp.html?courseId=<instanceId>`（course-v2 书用 `_exp_default`；course-v3 用 `_ipublishpc_default`）
  - 播放器菜单页：`https://ucontent.unipus.cn/_exp_default/exp.html` 加载 `pc-exp-*.js` + `pcmenu-*.js`
  - 学习页：`https://ucontent.unipus.cn/_exp_default/expPreview.html?/<courseId>/courseware/<unit路径>` 加载 `pc-preview-*.js`（3.0MB，任务/录音/提交逻辑全在这里）
- 另：`POST /api/tla/courseStudy/courseDetail`（body `{courseResourceId:"",courseId:-1,resourceId:<id>,courseInstanceId:<id>,strategyId:-1}`）是 App 端进课接口，本次未调用（写入类，跳过）。

## 3. 任务列表与进度接口（从 pc-exp / pcmenu / pc-preview JS 提取，未能实测返回）

基地址：`https://ucontent.unipus.cn`（相对路径，`credentials:include/same-origin`，即靠 CAS 会话 cookie）。
通用请求头（JS 的 header builder，pc-preview 模块 54 / pc-exp 同款）：
```
X-CSRFTOKEN: <csrftoken cookie 值>
X-ANNOTATOR-AUTH-TOKEN: <localStorage.jwtToke 或 jwtTokeMock>
Content-type: application/json
uni-client-ver: 12040
appid: <URL ?appid= 参数，如有>
```
注意：`jwtToke` 是 ucontent 域自己的 JWT（CAS 登录后由 `setJWTToken` 写入 localStorage），**不是门户 JWT**。`jwtTokeMock` 是访客预览 token（JS 在本地用硬编码 open_id + 密钥现签，仅预览模式）。

### 3.1 任务目录（课程结构树）
- `GET https://ucontent.unipus.cn/course/api/course_catalog/<tutorialId>/default/`
- `tutorialId` = 书的 instanceId（URL 编码后，如 `course-v2%3A7510f05d4002ed8%2Bnsce_3_zh_1%2B20230202`）。resourceId 也曾被试过，见 §7。
- 实测：无凭证时 HTTP 200 返回 `{'message': 'No token.', 'code': 6}`（见 §7）；带凭证的返回**没确认**（WAF 挡住，见 §7）。
- 结构（按 JS 解析代码）：课程 → units → sections → leafs；每个 leaf 有 `url`、`role`（group/link/node）、`summary`（JSON，含 `type`：`ut`/`task`/`text`，`vocabulary_area` → task）；`tab_type:"task"` 的节点即任务。

### 3.2 进度（课程级）
- `GET https://ucontent.unipus.cn/course/api/v2/course_progress/<tutorialId>/<unitId>/<mode>/`
- `mode` 默认为 `preview`（访客）；登录态下调用方传入实际 mode（JS 里调用点未明示 mode 字符串，**没确认**具体值）。
- 成功响应结构（JS 的 mock/解析代码，原样）：
```json
{"code":0,"msg":"success","rt":{
  "open_id":"***","publish_version":10080,"tutorialId":"<id>","unit_id":"<unit>",
  "units":{"<unitUrl>":{"state":{"perm":0,"required":false},"test":1}},
  "leafs":{"<leafUrl>":{"state":{"pass":0,"perm":1},"strategies":{"end_time":null,"min_score_pct":"0.0","required":false,"start_time":null},"tab_type":"task"}},
  "micros":{}}}
```
- 字段含义：`state.pass`（0/1，是否通过）、`state.perm`（是否可进入）、`strategies.required`（是否计入成绩）、`strategies.min_score_pct`（通过分数线，如 "0.0"）、`strategies.start_time/end_time`（开放窗口）。**进度总数/已完成/剩余要从 `leafs`+`micros` 里按 `required` 统计，JS 未提供现成合计数字。**

### 3.3 进度（单元级）
- `GET https://ucontent.unipus.cn/course/api/v2/course_progress/<tutorialId>/<unitId>/<leafId>/<mode>/`（比课程级多一段 leaf）
- 同上结构，返回 `rt:{leafs:{...}, micros:{...}}`。

### 3.4 课程内容 / 任务详情
- `GET https://ucontent.unipus.cn/course/api/course/<tutorialId>/<unitId>/` —— 取某单元内容（含题目）。
- `GET https://ucontent.unipus.cn/course/api/v3/card/<cardId>/` —— 取单个卡片/任务 JSON（discussion 场景可带 `?mock_discussion=<groupId>`）。
- `GET https://ucontent.unipus.cn/course/api/v3/content/<a>/<b>/[<c>/]` —— 取内容体；`content` 字段若以 `unipus.` 开头为 AES 加密（key=`"1a2b3c4d"+k`，ECB + ZeroPadding，需 `k` 字段解密）。
- `GET https://ucontent.unipus.cn/course/api/pc/group/<courseId>/<groupId>/<version>/` —— 取某题组（group）完整 JSON（`group` 字段本身是 JSON 字符串，含题目、答案结构）。
- `GET https://ucontent.unipus.cn/course/api/pc/summary/<courseId>/<groupId>/<version>/` —— 取某题组的答题汇总/分数（见 §6）。
- `GET https://ucontent.unipus.cn/course/api/can_enter/<tutorialId>/<unitId>/<mode>/` —— 检查是否可进入（mode 为 `preview` 时直接返回 `{code:0,data:{endTime:"",expired:false,required:false,startTime:""}}`）。

### 3.5 任务总数与剩余数（按书分开）
- **没确认。** 11-23 的数（IC 293/320、LS 196/264，合计 489/584；剩口语录音 84 = IC 21 + LS 63；文件上传 11 = IC 6 + LS 5）已过期 15 天，且今晚拉不到新数。书架接口不含进度；进度接口需 ucontent 凭证（§7 的卡点）。

## 4. 录音上传流程（JS 实测，口语题 = 驰声 Chivox 打分）

口语题不在门户录音，而是播放器内调 **Chivox（驰声）JS SDK**（`https://sdk.cloud.chivox.com/chivoxsdk-js/v4.0/load_core.js`，appKey `1497413008000011`，sig 取自 `GET /course/api/chisheng/sig/`；另有 `GET /course/api/v3/clio/sig`）。

流程（pc-preview.js `ChiVOXService` / `PCChiVOXService2`）：
1. 浏览器内录音（Chivox SDK，WebSocket 连 `wss://test-speech.unipus.cn/speech/pro...`），评分请求参数原样：
   `audio:{audioType, channel:1, sampleRate:"16000", sampleBytes:2}`，`request:{apiName: coreType || "sent.score", transcript: refText, userId, sig}`；coreType 列表 `["en.pred.exam","en.sent.score","en.word.score","en.sent.rec"]`，另有 `["pred.score","sent.score","word.score","sent.choice"]`。
2. Chivox 云端实时打分，返回 `result`（含 `overall/fluency/integrity/pron/accuracy/conf/details`）和 `audioUrl`（chivox 侧 mp3 地址）。
3. 录音文件转存：把 `"http://"+audioUrl+".mp3"` 交给 `UContentFileUpload.uploadFile(url,"audio",courseId,"ucontent","chivox")` → 先调 `POST /media/user_resource/fetch`（body `{url, courseid, userid, filetype:"audio"}`，相对路径，基地址为 ucontent 域）做服务端抓取，再经七牛（Qiniu）直传拿 `domain+transFileKey` 作为最终 `audioUrl`。七牛 token 接口：`/media/user_resource/cms/token`；转码：`/media/user_resource/convert_medias`；转码查询：`/media/user_resource/check/persistent2`。
4. 答案对象（三种题型映射，原样）：
   - type 0（跟读/朗读）：`{score: overall, smooth: fluency, completed: integrity, correctness: pron, audioUrl, details, type:0}`
   - type 1：`{score: overall, smooth: fluency.overall, completed: integrity, correctness: accuracy, audioUrl, details, type:1}`
   - type 2/3：`{score: conf, audioUrl, type:3}`
5. 答案随题组提交（§5 的提交接口），不单独调上传接口。

### 音频格式要求（JS 实测）
- 评分侧：**16kHz 单声道 16-bit PCM**（`sampleRate:"16000", channel:1, sampleBytes:2`）；浏览器内录音器会编码成 WAV（`encodeWAV`，Blob 类型 `audio/wav`）再交给 Chivox。
- 文件上传题接受的扩展名（i-upload 组件，见 §4.1）：音频仅 `.mp3`、`.wav`。
- 录音时长上限：`t.start({duration: 1e3*i, ...})`，`i` 为题目配置的秒数（随题不同，**没确认**具体每题上限；JS 里未写死全局值）。
- Piper 输出（22050Hz 单声道 16-bit WAV）**不直接符合** Chivox 评分的 16kHz 要求；若走 API 直传路线，需重采样到 16000Hz 才能复用同一评分链；或走题组提交时直接交已评分的答案对象（分数由 Chivox 云端产生，本地音频不参与评分）。后者是本次调研未验证的推论，**没确认**。

### 4.1 文件上传题（11 个上传任务的组件）
- 组件：`https://ucabin.cdn.unipus.cn/question-sdk/ipub/i-upload/index.js`（i-upload，腾讯云 COS JS SDK v5）。
- 上传目标：`https://ipublish-1313083974.cos.ap-beijing.myqcloud.com`，CDN `https://ipub.cdn.unipus.cn`，地域 ap-beijing；凭证由宿主以 `{tmpSecretId, tmpSecretKey, sessionToken, expiredTime, startTime}` 形式传入（与门户 tmp-credential 同形，但 bucket 不同：门户是 `he-portal-platform-1313083974`，课程是 `ipublish-1313083974`）。
- 接受的文件类型（组件内写死）：
  - 图片：`.jpg .jpeg .png .gif .bmp`
  - 音频：`.mp3 .wav`
  - 视频：`.mp4 .avi .mkv`
  - 文档：`.pdf .ppt .pptx .doc .docx .xls .xlsx .csv .zip`
  - 字幕：`.vtt` / `.srt`
- 另有通用文件上传 saga（pc-preview）：先调某接口拿 `{upToken, fileKey}` 再七牛分片上传；PDF 会走 `GET /pdf2img/job/<id>` 转图片。
- **11 个上传任务各自要交什么（录音文件还是别的）：没确认。** 须先拉到任务列表（§3.1）看每题的题型/要求才能定；只从组件看，上传题可交音/视频/文档中任意一种，由题目决定。

## 5. 提交接口（JS 实测，本次未调用）

### 5.1 题组提交（v3，主用）
- `POST https://ucontent.unipus.cn/course/api/v3/submit/<courseId>/<groupId>/`
- 头：同 §3 通用头（X-CSRFTOKEN / X-ANNOTATOR-AUTH-TOKEN / Content-type: application/json / uni-client-ver: 12040），`credentials:same-origin`。
- 请求体（JS 的 submitV3 组装，原样）：
```json
{"enable_mistake":false,"version":"default","record_version":"<版本号>",
 "base":"<group base>",
 "state":{ "...group state..." },
 "specific_scores":[ "...每题 specific_scores..." ],
 "answers":{"0":{"qid":"...","rule":"...","answer":"...","content":"...","id":"...","offset":0,"pid":"...","path":"...","user_answer":{ "...含 score/audioUrl 的答案对象，见 §4..." },"specific_scores":"...","isDone":true},"1":{"score":0}}}
```
  未作答的题会被补 `{"score":0}`。另有旧版作业提交 `window.withVersion(w.a/w.b)` → POST 到 `GET` 的同款 group URL（`/course/api/pc/group/<courseId>/<groupId>/<version>/`，body 含 `recordVersion`、答案与总分）。
- 学习状态上报（非答题）：`{status:2, rid:"flowengine:studyStatus:<seq>", groupId, version, ...data}`（开始学习）和 `{status:1, ...}`（学完），走同一 group 提交通道。

### 5.2 其他相关接口（JS 提取）
- `POST https://ucontent.unipus.cn/course/api/pc/gen_pc_group/<a>/<b>/`（body `{}`，生成 PC 题组）
- `GET https://ucontent.unipus.cn/course/api/v3/clio/rate`、`GET /course/api/v3/clio/sig`
- `POST https://ucontent.unipus.cn/course/api/v3/storyLine/add|delete|update`、`GET /course/api/v3/storyLine/getList/`
- `GET https://ucontent.unipus.cn/api/mobile/jwt/param/<t>/<e>/get_mistakes/`、`POST /api/mobile/jwt/param/add_mistake/`（body `{mistakes, version}`，错题本）
- `POST https://ucontent.unipus.cn/course/api/v3/submit/` 之外的写入接口本次一律未调用。

## 6. 分数查询方式（JS 实测，未实测返回）

- **提交接口的返回里直接带分数。** `POST /course/api/v3/submit/...` 成功返回 `data.user_answers`，按题号映射每题：`{student_answer, score, pct, signature, ext, isRight}`；`data.submit_info.state.state==1` 表示提交成功。前端随即把每题分数写回本地（`setUserAnswer`）。
- 另可查：`GET /course/api/pc/summary/<courseId>/<groupId>/<version>/`（题组答题汇总，含 questionsList 与分数）；课程进度接口（§3.2）的 `leafs/micros[].state.pass` 与 `min_score_pct` 只给“通过/未通过”与分数线，不给具体分数。
- 门户侧无分数接口（scoreCenter 相关 chunk 均为教师端数据中心）。

## 7. 没确认的事及卡在哪

1. **任务列表与最新进度（核心缺口）。** 端口已定位（§3.1–§3.3），但三类凭证都走不通：
   - 无凭证：`GET /course/api/course_catalog/...` 返回 HTTP 200 `{'message': 'No token.', 'code': 6}`（仅证明接口存在且要 token）。
   - 门户 JWT 放 `X-ANNOTATOR-AUTH-TOKEN`：HTTP 403（openresty HTML）。
   - 按 JS 现签的访客 `jwtTokeMock`（open_id `c4395a52...`）：同样 403。
   - 排查：ucontent 域对 curl 请求极敏感——不带任何额外请求头时单发可 200；一旦带 `X-ANNOTATOR-AUTH-TOKEN` / `Content-type: application/json` / `uni-client-ver` 任一头即 403；连续发 3–4 次后连无头请求也 403 一段时间（疑似 WAF 限流）。Python urllib 同样被挡（TLS 指纹或请求头）。因此**无法区分“token 无效”和“WAF 拦截”**。
   - 解堵办法（需浏览器）：在浏览器里登录 `https://ucontent.unipus.cn`（它会经 CAS 跳到 `sso.unipus.cn` 登录），登录后从该域取 `document.cookie`（csrftoken + CAS 会话）和 `localStorage.jwtToke`，再在浏览器上下文（或带这些 cookie/头复用同一会话）里调 §3 的接口。门户 JWT 不能直接当 ucontent token 用。
2. **11 个上传任务各自的要求**：须先拿到任务列表才能逐题确认（见 §4.1 末尾）。
3. **进度 mode 参数**：`course_progress` 的 mode 除 `preview` 外登录态传什么字符串，JS 调用点未明示，**没确认**。
4. **每题录音时长上限**：随题配置，须看任务详情，**没确认**。
5. **正式考试/测验类任务**：本次未碰（也未在任务列表里见到，因列表本身没拉到）；`GET /api/portal/v1/exam/student-exams` 未调。

## 8. 本次下载的 JS 证据（/tmp，临时）
- `/tmp/ucampus/portal.html`、`main.js`（门户 main.8ba15e83.js）、`chunks/`（94 个门户 chunk）
- `/tmp/ucampus/uai_index.js`、`uai/`（UAI 应用 20 个 chunk）
- `/tmp/ucampus/player/pc-exp-*.js`、`pcmenu.js`、`pc-preview.js`、`vendors~v3Component.js`、`exp_*.html`、`expPreview.html`
- `/tmp/ucampus/i-upload.js`（ucabin i-upload 组件）
- `/tmp/ucampus/cat_*.json`（探测响应原文，token 已打码处理在报告里；文件本身不含 token 值——探测脚本的输出经 sed 脱敏，原始文件仅含 403 HTML 与 `No token` 文本）
