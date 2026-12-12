# LinguaFlow · AI 语言学习应用

一款接入大模型 API 的中英混合写作 / 对话 / 词汇学习应用。

**[在线使用 LinguaFlow](https://airzhixian-cloud.github.io/linguaflow-with-chat/)** · [对话练习](https://airzhixian-cloud.github.io/linguaflow-with-chat/#chat) · [下载单文件版](https://github.com/airzhixian-cloud/linguaflow-with-chat/raw/refs/heads/main/linguaflow.html)

网页版默认使用离线演示，打开即可练习。GitHub Pages 提供静态前端，在线模型需要在「API 设置」中配置支持浏览器跨域请求的服务。使用独立后端时，请填写 HTTPS 接口地址，并允许来源 `https://airzhixian-cloud.github.io`。

## 📦 文件
- `linguaflow.html` — 完整前端单文件应用（HTML + CSS + JS）
- `server.py`      — 可选 FastAPI 本地代理，提供网页入口、结构化学习接口和模型转发
- `README.md`      — 本文档

## 🚀 快速开始

### 方式 A：离线演示（默认）

打开 `linguaflow.html`，选择「工作邮件」，点击「分析与翻译」。可以单独应用或忽略建议，收藏拼写纠错，再用「用生词对话」练习表达。离线模式使用有限词典、改写规则和预设对话。

### 方式 B：浏览器直连

在「API 设置」中选择 OpenAI、DeepSeek 或自定义兼容接口，核对 Base URL 和模型名称，填写密钥，测试连接后保存。测试会发送简短的模型请求，遇到明确的兼容性错误时可能重试一次。自定义接口允许留空密钥。浏览器直连需要服务允许跨域访问。

使用 Astra 时，在 OpenAI 模型名称下点击 `gpt-6.3-astra`，保留默认地址 `https://api.openai.com/v1`，输入当前 API 项目的密钥并点击「测试连接」。确认连接成功后保存。该项目需要有相应的模型访问权限。

### 方式 C：本地后端代理

使用 Python 3.10+，在服务端环境中配置 `OPENAI_API_KEY`。可选的 `OPENAI_BASE` 和 `LF_MODEL` 分别指定模型服务地址和默认模型。

```bash
python3 -m pip install fastapi uvicorn httpx 'pydantic>=2'
python3 -m uvicorn server:app --host 127.0.0.1 --port 8100
```

访问 `http://127.0.0.1:8100/linguaflow.html`，进入「API 设置」选择「LinguaFlow 后端代理」。Base URL 使用 `http://127.0.0.1:8100/v1`，模型留空时使用服务端默认值。后端默认支持本机页面和本地文件来源，可通过 `LF_ALLOWED_ORIGINS` 指定逗号分隔的来源列表。公开部署前需配置身份验证和用量限制。

## ✨ 核心功能

| 模块 | 说明 |
|---|---|
| ✍️ 智能写作 | 手动或停笔分析、可撤销的分项修改、中英翻译、草稿与历史、隐藏答案再写一次 |
| 💬 对话练习 | 五个独立场景和生词对话，支持选择纠错强度、朗读和浏览器语音输入 |
| 📚 词汇本   | 自动收词、收藏纠错、先回忆再揭晓、四档间隔复习、选词对话及 JSON 导入导出 |
| 🎨 智能改写 | 同一句生成正式 / 口语 / 学术三种风格 |
| 📊 学习报告 | 按本地日期统计本周练习、近七天趋势、每百词建议和复习自评 |
| 🏆 学习进度 | XP 记录参与度，完成写作分析、对话或复习后计入打卡。旧版累计数据保留，按日统计从升级后开始 |

## 🔧 技术要点
- 单文件 SPA，零构建依赖，localStorage 持久化
- 网页与后端对 `gpt-6.3-astra` 省略 `temperature` 和 `response_format`。若 OpenAI 官方接口明确拒绝该模型使用 Chat Completions，会用同一模型尝试 Responses API。直连成功后，本页面后续 Astra 请求会复用该接口。
- 对其他模型，浏览器遇到明确的 `temperature` 或 `response_format` 参数错误时，会移除对应参数重试一次。
- 后端另提供 `/api/analyze`、`/api/chat`、`/api/rewrite`、`/api/report`，使用 Pydantic 校验结构化回复
- 浏览器原生 SpeechSynthesis 实现朗读，无需额外 TTS

## 🗺 架构图
```
┌──────────────┐   HTTPS   ┌─────────────┐   HTTPS   ┌──────────┐
│  Browser SPA │──────────▶│  FastAPI    │──────────▶│  OpenAI  │
│ linguaflow   │◀──────────│  Backend    │◀──────────│  / 其他  │
└──────────────┘           └─────────────┘           └──────────┘
       │ localStorage: vocab / stats / cfg
```

## 🔒 隐私
- 保存设置时仅持久化服务类型、地址和模型名称。直连密钥在刷新页面后需重新输入。旧版用户重新保存设置即可移除旧配置中的本地密钥。
- 草稿、最近 20 篇分析原文、词汇和学习进度保存在当前浏览器的当前来源中。更换来源前可导出词汇备份。
- 开启停笔分析后，停止输入约 1.8 秒会自动请求所选服务。语音识别取决于浏览器、系统和麦克风权限。

## 回归测试

安装后端依赖后运行 `python3 -m unittest -v`。浏览器测试需要 Playwright 1.45 及以上版本和 Chromium，可用 `python3 -m pip install 'playwright>=1.45'` 和 `python3 -m playwright install chromium` 安装。缺少浏览器依赖时会跳过界面测试。测试使用本地页面和模拟模型响应。
