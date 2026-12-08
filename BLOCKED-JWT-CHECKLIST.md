# U校园口语任务 — 仍被 JWT 卡住、拿到 JWT 后实测才能确认的事项清单

日期：2026-12-08（脚手架搭建时）
依据：`UCAMPUS-ORAL-REPORT-2026-11-24.md` + `ucampus_client.py`
状态：只做准备。未登录、未提交、未调任何需要凭证的接口。
浏览器任务正在另行取 JWT，本清单不重复那一步，只列取到之后的事。

## 0. 前置：JWT 本身（浏览器任务正在取）
- [ ] 从浏览器 localStorage `PORTAL_STATE_PERSISTENT` 取到 `tokenInfo.jwt`、
      refresh token `rt`、`openId` 三个值。
- [ ] JWT 有效期一般较短，拿到后尽快用于下面第 1–2 项；`rt` 留作续期。
- [ ] 续期接口 `POST /sso/4.0/sso/refresh_jwt` 的请求体字段未确认，
      见第 6 项。

## 1. API 是否绕得过「U校园认证」那道墙（报告 §2 的关键未验证问题）
- [ ] `GET https://uai.unipus.cn/api/account/user/info`
      （`Authorization: Bearer <jwt>`）实测返回。
- [ ] 看返回里是否有用户信息 / 学校绑定状态；若返回正常，说明 API
      只认 JWT + openId，网页认证失败不影响接口调用。
- [ ] 若返回绑定类错误（如提示未绑定学校），则 API 路线不通，
      须另想办法（届时再定，不要先假设）。

## 2. 进度重核（2026-11-23 的数已过期 15 天）
- [ ] `GET https://uai.unipus.cn/api/cmgt/course/my/bookshelf`
      实测返回，核对 IC / LS 两本书。
- [ ] IC 是否还是 293/320、LS 是否还是 196/264（合计 489/584）。
- [ ] 剩余口语录音是否还是 84 个（IC 21 + LS 63），
      文件上传是否还是 11 个（IC 6 + LS 5）。
- [ ] 用户 11 月 23 日之后是否自己做过任务——以实测数为准重排任务清单。

## 3. 任务列表接口（脚手架中为占位，绝不编造）
- [ ] 进书打开课程播放器，抓播放器 JS（报告明确：播放器不在门户 main.js 里）。
- [ ] 用脚手架 `UcampusClient.discover_player_endpoints(js_text)` 提取候选
      `/api/...` 路径，人工逐条确认哪条是任务列表。
- [ ] 逐个剩余任务拉取：题型（跟读 / 角色扮演 Scripts / Hints / 口语汇报）、
      原文、要求、是否可重录。

## 4. 录音上传接口与 COS 流程（脚手架中为占位，绝不编造）
- [ ] 从播放器 JS 确认录音上传的真实接口路径与提交字段。
- [ ] `GET /api/portalconfig/v1/cos/tmp-credential` 实测返回字段
      （bucket / region / tmpSecretId / tmpSecretKey / sessionToken 等），
      以实测为准，不预设。
- [ ] 确认流程：音频先传 COS → 拿文件 key → 交给任务接口，
      还是直接 POST 音频给任务接口。
- [ ] 确认音频格式要求：接受 wav 还是 mp3、采样率、时长上限。
      Piper 输出为 22050Hz 单声道 16bit WAV，是否需要转码待确认。

## 5. 口语任务的评分与稿子规则（影响 TTS 文本写法）
- [ ] 跟读/朗读类：ASR 是否只比对原文文本（是则 TTS 照原文念即可）。
- [ ] 角色扮演 Scripts 模式：是否同理照稿读。
- [ ] Hints 模式（按中文提示自由对话）：需先写好稿子再合成，稿子长度与
      结构要求待拉取任务后定。
- [ ] 口语汇报类：上传音频是否同样走 ASR 打分，还是只记完成。

## 6. JWT 续期（接口地址已确认，请求体字段待核实）
- [ ] 对照 `https://birdflock.unipus.cn/rel/fe/usso/1.12.1/usso.min.js`
      或实测登录流量，确认 `POST /sso/4.0/sso/refresh_jwt` 的请求体字段名
      （候选 `{"rt": ...}` 或 `{"refreshToken": ...}`，二选一后才能定）。
- [ ] 确认后把字段填入 `ucampus_client.py` 的 `refresh_jwt()`，
      删掉其中的 TODO 与 NotImplementedError。

## 7. 11 个文件上传任务的要求
- [ ] 逐个拉取任务要求：要什么文件（文档 / 音频 / 视频）、格式、大小限制。
- [ ] 能生成的再生成（如口语汇报音频）；不能确定的跳过并注明，
      不要猜着交。

## 8. 提交后复核（每批提交后必做）
- [ ] 提交后重新拉取书架进度，确认任务状态翻转为已完成、进度数变化。
- [ ] 抽查一两条已提交任务的评分/状态是否正常回写。

## 不被 JWT 卡住的部分（已完成）
- Piper TTS 管线：2026-12-08 复测可用（piper 1.2.0，lessac 女声，
  22050Hz 单声道 16bit；30 词句约 4.6 秒音频）。
- API 客户端脚手架：`ucampus_client.py`（已编译、本地合成测试通过，
  无 JWT 时干净报错、未发任何网络请求）。
- 注意：默认音色为女声；用户是男生，如介意可换 `en_US-ryan-medium`
  或 `en_US-arctic-medium`（需另行下载，本目录暂无）。
