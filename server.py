"""
LinguaFlow - FastAPI 后端参考实现
============================================
可选的服务器端代理，用于：
  1) 隐藏真实 API Key（前端只与本服务通信）
  2) 统一限流、日志、缓存
  3) 聚合多家 LLM (OpenAI / DeepSeek / Qwen / Claude)

运行：
    pip install fastapi uvicorn httpx pydantic
    export OPENAI_API_KEY=sk-xxx
    uvicorn server:app --reload --port 8000

前端配置：
    Provider = custom
    Base URL = http://localhost:8000/v1
    API Key  = (留空或任意)
"""
import os, json, httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

app = FastAPI(title="LinguaFlow Backend")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

OPENAI_BASE = os.getenv("OPENAI_BASE", "https://api.openai.com/v1")
OPENAI_KEY  = os.getenv("OPENAI_API_KEY", "")
DEFAULT_MODEL = os.getenv("LF_MODEL", "gpt-4o-mini")

# -------- System Prompts --------
SYS_ANALYZE = """You are GRAMMAR_ANALYZER for a Chinese-English language learning app.
Given mixed Chinese-English text, return strict JSON:
{
  "issues":[{"type":"spelling|grammar|punctuation","original":"","suggestion":"","explanation":"简体中文"}],
  "translations":[{"original":"<chinese fragment>","english":"","reason":"简体中文解释为何选此译法"}],
  "polished":"final polished English sentence",
  "fluency":0-100,
  "level":"A1|A2|B1|B2|C1|C2",
  "tone":"商务|学术|日常|正式|口语",
  "vocab":[{"word":"","pos":"","cn":"","example":""}]
}
Rules:
- Fix ONLY real errors; don't invent issues.
- For Chinese fragments, choose the most context-appropriate English expression.
- All explanations in Simplified Chinese."""

SYS_ROLEPLAY = """You are ROLEPLAY. Play the assigned role in scene="{scene}".
Reply naturally in English (max 2 sentences). If user inputs Chinese, infer intent.
Return JSON: {{"reply":"...", "correction": "<optional gentle correction in Chinese>" or null}}."""

SYS_REWRITER = """You are REWRITER. Rewrite the user sentence in three distinct styles.
Return JSON: {"formal":"", "casual":"", "academic":""}"""

SYS_REPORT = """You are REPORT. Given user weekly stats JSON, write a friendly learning report
in Simplified Chinese, 3-4 sentences, highlighting 1 strength and 1 concrete tip.
Return JSON: {"summary":"..."}"""

# -------- Shared LLM call --------
async def chat_json(messages, temperature=0.3, model=None):
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            f"{OPENAI_BASE}/chat/completions",
            headers={"Authorization": f"Bearer {OPENAI_KEY}"},
            json={
                "model": model or DEFAULT_MODEL,
                "messages": messages,
                "temperature": temperature,
                "response_format": {"type": "json_object"},
            },
        )
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])

# -------- Models --------
class AnalyzeReq(BaseModel):
    text: str

class ChatReq(BaseModel):
    scene: str
    history: List[Dict[str, str]]

class RewriteReq(BaseModel):
    text: str

class ReportReq(BaseModel):
    stats: Dict[str, Any]

# -------- Endpoints --------
@app.post("/api/analyze")
async def analyze(req: AnalyzeReq):
    return await chat_json([
        {"role":"system","content":SYS_ANALYZE},
        {"role":"user","content":f"TEXT:\n{req.text}"}
    ])

@app.post("/api/chat")
async def chat(req: ChatReq):
    sys = SYS_ROLEPLAY.format(scene=req.scene)
    return await chat_json(
        [{"role":"system","content":sys}, *req.history[-10:]],
        temperature=0.7
    )

@app.post("/api/rewrite")
async def rewrite(req: RewriteReq):
    return await chat_json([
        {"role":"system","content":SYS_REWRITER},
        {"role":"user","content":req.text}
    ], temperature=0.8)

@app.post("/api/report")
async def report(req: ReportReq):
    return await chat_json([
        {"role":"system","content":SYS_REPORT},
        {"role":"user","content":json.dumps(req.stats, ensure_ascii=False)}
    ])

# -------- OpenAI-compatible passthrough (so前端可直接当作 /v1 使用) --------
@app.post("/v1/chat/completions")
async def passthrough(body: dict):
    if not OPENAI_KEY:
        raise HTTPException(500, "OPENAI_API_KEY not set")
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            f"{OPENAI_BASE}/chat/completions",
            headers={"Authorization": f"Bearer {OPENAI_KEY}"},
            json=body,
        )
        return r.json()

@app.get("/")
def root():
    return {"ok": True, "model": DEFAULT_MODEL}
