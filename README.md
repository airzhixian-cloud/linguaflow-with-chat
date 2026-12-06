# LinguaFlow · AI 语言学习应用

一款接入大模型 API 的中英混合写作 / 对话 / 词汇学习应用。

## 📦 文件
- `linguaflow.html` — 完整前端单文件应用（HTML + CSS + JS）
- `server.py`      — 可选 FastAPI 后端代理（隐藏 API Key、统一 Prompt）
- `README.md`      — 本文档

## 🚀 快速开始

### 方式 A：纯前端 + OpenAI（最快）
1. 直接用浏览器打开 `linguaflow.html`
2. 点击右上角 "未配置 API" → 选择 Provider = OpenAI
3. 粘贴 API Key，保存即可

### 方式 B：离线演示模式（无需 Key）
在设置中选择 Provider = mock，即可体验所有界面和交互逻辑。

### 方式 C：后端代理（推荐生产）
```bash
pip install fastapi uvicorn httpx pydantic
export OPENAI_API_KEY=sk-xxxx
uvicorn server:app --reload --port 8000
```
前端设置：Provider = custom，Base URL = `http://localhost:8000/v1`

## ✨ 核心功能

| 模块 | 说明 |
|---|---|
| ✍️ 智能写作 | 实时检测拼写/语法错误 + 中英混输自动翻译 + 润色 + 语气判定 |
| 💬 对话练习 | 5 个场景：咖啡店、面试、机场、闲聊、辩论 |
| 📚 词汇本   | SRS 间隔重复算法自动安排复习（5 级：1min → 1h → 1d → 3d → 7d） |
| 🎨 智能改写 | 同一句生成正式 / 口语 / 学术三种风格 |
| 📊 学习报告 | 统计错误类型分布，AI 生成个性化建议 |
| 🏆 游戏化   | XP、连续打卡、CEFR 等级（A1→C2） |

## 🔧 技术要点
- 单文件 SPA，零构建依赖，localStorage 持久化
- LLM 调用统一走 `/v1/chat/completions`（OpenAI 兼容），可无缝切换 DeepSeek / 通义 / Moonshot
- 所有结构化输出通过 `response_format: json_object` + 严格 JSON Schema
- Prompt 全部在 `server.py` 顶部，方便调优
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
- 演示模式下，API Key 仅存在本地 localStorage
- 生产部署请使用后端代理，不要在前端暴露真实 Key
