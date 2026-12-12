# LinguaFlow 2.2 · AI 英语学习助手

**[在线使用](https://airzhixian-cloud.github.io/linguaflow-with-chat/)** · [日常英语](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat) · [英语 × 情商](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat/eq) · [下载单文件版](https://github.com/airzhixian-cloud/linguaflow-with-chat/raw/refs/heads/main/linguaflow.html)

用中英混合草稿练写作，理解修改理由，收藏易错表达，再练对话和拼写。打开网页即可离线演示，无需注册。GitHub Pages 托管静态前端，在线模型和账户同步分别按需配置。

## 体验新版

| 页面 | 推荐操作 |
| --- | --- |
| [智能写作](https://airzhixian-cloud.github.io/linguaflow-with-chat/#write) | 点「工作邮件」，展开「写作教练」，选择 A2 至 C1 水平、用途和重点。分析后查看翻译、语法规则、例句和填空练习。可以分项修改、撤销、收藏错因或隐藏答案重写。 |
| [对话练习](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat) | 选择五个场景之一或使用生词对话。设置纠错模式，点击「听读跟练」调速听示范并跟读，或开启「连续语音」。 |
| [英语 × 情商](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat/eq) | 保留自己的原话，逐项查看英文校对。对着中英文示范练习语气、跟读和重练。支持自建情境、日记、技能工具箱和五次复习计划。 |
| [词汇本](https://airzhixian-cloud.github.io/linguaflow-with-chat/#vocab) | 添加一张带释义的词卡，练习拼写。答错后到「薄弱词专项」重练。也可以翻卡自评、选词对话或导入导出词卡。 |
| [智能改写](https://airzhixian-cloud.github.io/linguaflow-with-chat/#rewrite) | 从写作区导入草稿，对比正式、口语、学术三种风格，朗读或回填写作区。 |
| [学习报告](https://airzhixian-cloud.github.io/linguaflow-with-chat/#report) | 查看本周练习、近七天趋势、写作建议分布、拼写及自评结果，并按建议继续练习。 |
| 账户与数据 | 点击右上角云朵图标，导出加密备份，或登录自己的同步服务。 |

### 第一次练习英语与沟通

1. 打开「对话练习 → 英语 × 情商」，搜索「加班」，选择「拒绝老板的额外加班」。点击「开始本地练习」即可试用，不需要 API 或账户。
2. 尝试回答 “I can't come in on Saturday. I can hand over the slides by Friday.” 先说明界限，再提出能做到的交接安排。也可以用英语听写或中英混合打字。
3. 在电脑右侧或手机「双项反馈」里查看英语用法、沟通建议和示范。将 hand over 加入词汇本。若对方追问能否只来两小时，展开「下一句怎么接」再练一句。
4. 点「结束复盘」，可先自评。直接完成复盘会回顾已有反馈，在线模式另可主动请求「AI 整场复盘」。选择「重练关键一句」换个策略，再对照两次说法。

内置 6 类共 18 个情境和 9 项技能，支持情景对话、角色互换、多人模拟和重练原话。情境、行为标准、训练流程及插画来自 [EQ Coach](https://github.com/airzhixian-cloud/eq-coach/tree/79b19816127fcda8f0d1202b4965f1f831cfdf71)。[练习指南](EQ_COACH.md) 介绍自建情境、成长记录、隐私和在线请求。

### 对照原句和双语示范

在「伴侣冷战后破冰」试着回复 `I am not want to figth,too.`。对话保留原文，下方给出 `I don't want to fight either.`，展开可看语法、拼写和措辞的理由。电脑右侧或手机「双项反馈」会给出符合角色关系的中英文说法。点「看中文回想」先自己试说，或点「重练这句」把校对版放进草稿继续修改。

英语 × 情商练习默认把能定位到本人原话的单词拼错记录成词卡，例如 `figth → fight`。点「去练对话错词」或在词汇本选择「对话拼写」，可只测这组词。练习前可取消自动收词，设置记在当前浏览器。「自由对话」不校对、不收词。[查看完整示例和限制](EQ_COACH.md#原句校对与中文示范)。

### 练习结果怎么看

- 复习间隔随单词难度和个人答题情况调整。拼写正确率按实际答题次数计算。普通词忽略大小写，纠错词区分大小写。按词卡目标表达核对，近义答案未必计为正确。
- 自评记住率只统计翻卡时选择「记住了」或「很轻松」的比例。报告对比上周相同的星期范围。XP 记录参与度，写作分析、对话或复习都会计入打卡。
- 跟练逐词比对浏览器转写与目标句，不能衡量音素、口音或流利度。语音识别取决于浏览器支持、网络和麦克风授权。无法启用语音时可继续打字。
- 本地沟通提示使用中英文关键词，不计算等级。AI 行为等级仅针对本次练习中能够引用的具体表达。请结合语境自行判断，不作为个人情商测量。

## 连接模型

### 默认离线演示

直接打开 `linguaflow.html` 或访问网页版。离线模式使用有限词典、示例规则和预设对话，适合熟悉操作。在线模型可分析更多自由输入。

### 浏览器直连

在「API 设置」中选择 OpenAI、DeepSeek 或自定义兼容服务，核对 Base URL、模型名称和密钥。直连需要服务允许浏览器跨域访问。只向可信服务发送个人密钥，自定义服务允许留空。

1. 使用 Astra 时，选择 OpenAI、`https://api.openai.com/v1` 和 `gpt-6.3-astra`，接口先用「自动选择」。
2. 输入密钥并点「测试连接」。测试会要求模型返回 `{"ok":true}`，可能产生费用。核对请求路径、服务返回的模型标识和耗时，成功后保存。服务未提供模型标识时会明确标注。
3. 如提示接口不兼容，可指定 Responses 再测试。明确指定接口后不会自动切换路径。模型权限、组织验证和额度问题需由对应 API 项目处理。无需向他人提供密钥或完整网络日志。

Astra 省略 `temperature` 和 `response_format`。自动模式中，若 OpenAI 官方服务明确拒绝 Chat Completions，应用会以同一模型尝试 Responses API。直连成功后本页复用该接口。其他模型在明确拒绝可选参数时可去除对应参数重试一次。应用不会自动更换模型。

### 可选的本地模型代理

使用 Python 3.10+。在服务端配置 `OPENAI_API_KEY`，可选 `OPENAI_BASE` 和 `LF_MODEL` 指定服务地址和默认模型。

```bash
python3 -m pip install fastapi uvicorn httpx 'pydantic>=2'
python3 -m uvicorn server:app --host 127.0.0.1 --port 8100
```

访问 `http://127.0.0.1:8100/linguaflow.html`，在「API 设置」选择「LinguaFlow 后端代理」。Base URL 为 `http://127.0.0.1:8100/v1`，模型留空时使用服务端默认值。还提供 `/api/analyze`、`/api/chat`、`/api/rewrite`、`/api/report` 结构化接口。通过 `LF_ALLOWED_ORIGINS` 配置以逗号分隔的允许来源。

公开代理前需配置 HTTPS、身份验证和用量限制。网页版来源为 `https://airzhixian-cloud.github.io`。同步账户登录只管理学习记录，不能保护模型代理。

## 换设备或备份

**加密文件**　打开「账户与数据 → 加密备份」，输入 10 至 128 个字符的独立密码并导出 `.lfbackup`。在另一台设备输入相同密码，选择「恢复文件」，核对记录数量再确认。密码丢失无法恢复。词汇本的普通 JSON 导出只包含词卡，内容未加密。

**云端同步**　先在可信服务器[配置独立同步服务](SYNC.md)或[使用 Docker 部署](deploy/README.md)，设置邀请码。在「云同步」填写 HTTPS 服务地址，注册并登录。第一台设备手动上传，另一台登录后刷新、核对版本并下载。服务使用 SQLite，每个账户保存最新一份加密快照。可清空云端或永久注销账户。

**覆盖规则**　上传和下载会替换目标端整份学习记录，不自动合并。两端都有新内容时，请先分别导出文件。其他设备刚刚更新过云端版本时，迟到的写入会被拒绝。恢复将刷新页面，临时对话和本页登录状态会丢失。退出账户会保留本机记录。

## 隐私

- 草稿、最近 20 篇分析原文、词汇和进度保存在当前浏览器的当前站点中。多人共用设备建议使用不同浏览器配置文件，或备份后从「包含哪些数据？」清除本机学习记录。
- 文件备份和账户同步均在浏览器内加密，包含词卡（含已收录的错拼与正确拼写）、复习进度、练习统计、写作草稿与历史、偏好、情商复盘统计、收藏、计划，以及主动保存的自建情境、日记、行动和重练对照句。模型设置、密钥、完整聊天、临时自评和录音不会写入备份。
- 保存模型设置只持久化服务、地址、模型名称及接口偏好。直连密钥刷新后需重新输入。旧版用户重新保存设置可移除旧配置中的本地密钥。
- 开启停笔分析后，停止输入约 1.8 秒会自动分析。在线写作会发送当前草稿、学习目标及相关错因分类计数。
- 浏览器供应商可能联网处理语音。应用不保存录音。在线连续语音会把识别文本发给所选模型，每次开启最多 5 轮，可随时停止。

## 开发与测试

前端 `linguaflow.html` 包含全部 HTML、CSS、JavaScript 和离线练习内容，无需构建。直接打开单文件以图标代替情境插画。要显示原版插画，在项目根目录运行 `python3 -m http.server 3000 --bind 127.0.0.1` 并访问 `http://127.0.0.1:3000/#chat/eq`。

仓库的 `index.html` 保留页面地址片段并跳转到应用。GitHub Pages 从 `gh-pages` 分支根目录发布。该分支的两个 HTML 入口均使用测试通过的完整应用，另需保留 `.nojekyll` 和同一版本的 `assets/eq/`。

安装上述后端依赖后执行以下命令。

```bash
python3 -m pip install 'playwright>=1.45'
python3 -m playwright install chromium
python3 -B -m unittest -v
```

缺少 Playwright 或 Chromium 时会跳过浏览器测试。模型和语音使用模拟响应。跨设备联测以两个独立浏览器会话访问本机静态网页、独立同步服务和临时数据库。
