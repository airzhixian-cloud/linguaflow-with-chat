"""LinguaFlow 本地代理。将 OPENAI_API_KEY 配置在服务端，随后运行
uvicorn server:app --host 127.0.0.1 --port 8100
可直接打开 /linguaflow.html，前端使用本机代理的 /v1 地址。
"""
import json
import os
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

app = FastAPI(title="LinguaFlow Backend")

# The optional scene illustrations are also served by GitHub Pages.
artwork = Path(__file__).parent / "assets" / "eq"
if artwork.is_dir():
    app.mount("/assets/eq", StaticFiles(directory=artwork), name="eq-art")

OFFICIAL_BASE = "https://api.openai.com/v1"
OPENAI_BASE = os.getenv("OPENAI_BASE", OFFICIAL_BASE).rstrip("/")
OPENAI_KEY = os.getenv("OPENAI_API_KEY", "").strip()
DEFAULT_MODEL = os.getenv("LF_MODEL", "gpt-4o-mini").strip()

# file:// 页面使用 null 来源。明确配置来源列表时，覆盖本地开发默认值。
origins = os.getenv("LF_ALLOWED_ORIGINS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["null"] if origins is None else [s.strip() for s in origins.split(",") if s.strip()],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?" if origins is None else None,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
    expose_headers=["Retry-After"],
)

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

# -------- Requests and model outputs --------
NonEmpty = Annotated[str, Field(min_length=1)]


class TextReq(BaseModel):
    text: NonEmpty


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: NonEmpty


class ChatReq(BaseModel):
    scene: NonEmpty
    history: list[Turn] = Field(min_length=1)


class ReportReq(BaseModel):
    stats: dict[str, Any]


class Issue(BaseModel):
    type: Literal["spelling", "grammar", "punctuation"]
    original: NonEmpty
    suggestion: str
    explanation: str


class Translation(BaseModel):
    original: NonEmpty
    english: NonEmpty
    reason: str


class Vocabulary(BaseModel):
    word: NonEmpty
    pos: str = ""
    cn: str
    example: str = ""


class Analysis(BaseModel):
    issues: list[Issue]
    translations: list[Translation]
    polished: NonEmpty
    fluency: float = Field(ge=0, le=100)
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2"]
    tone: str
    vocab: list[Vocabulary]


class ChatReply(BaseModel):
    reply: NonEmpty
    correction: str | None = None


class Rewrite(BaseModel):
    formal: NonEmpty
    casual: NonEmpty
    academic: NonEmpty


class Report(BaseModel):
    summary: NonEmpty


# -------- Shared, non-streaming model transport --------
def rejection_reason(response: httpx.Response) -> str | None:
    """Only forward known error categories, never the provider's raw message."""
    if response.status_code not in (400, 404, 422):
        return None
    try:
        data = response.json()
    except ValueError:
        data = None
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        param = error.get("param")
        code = error.get("code")
        message = str(error.get("message", "")).lower()
    else:
        param = code = None
        message = response.text.lower()

    if any(phrase in message for phrase in ("does not exist", "model not found", "do not have access")):
        return "model"
    if response.status_code != 404:
        if param in ("temperature", "response_format"):
            return param
        # Some compatible providers only include a message in their error response.
        if not param and "temperature" in message:
            return "temperature"
        if not param and ("response_format" in message or "json_object" in message):
            return "response_format"

    endpoint_errors = (
        "not a chat model", "unsupported endpoint", "use the responses api",
        "use /v1/responses", "only supported in the responses api", "only supports the responses api",
    )
    if code == "unsupported_endpoint" or any(term in message for term in endpoint_errors):
        return "endpoint"
    if ("chat/completions" in message or "chat completions" in message) and any(
        term in message for term in ("not supported", "does not support", "unsupported model")
    ):
        return "endpoint"
    if param == "model" or code in ("model_not_found", "invalid_model", "unsupported_model"):
        return "model"
    return None


def responses_message(data: dict) -> dict:
    """Adapt a completed Responses result to the chat shape used throughout the app."""
    if data.get("status", "completed") != "completed":
        raise HTTPException(502, "模型未完成回复，请缩短输入或稍后重试")
    text = data.get("output_text") or "".join(
        part["text"]
        for item in data["output"]
        if item.get("type") == "message" and item.get("role", "assistant") == "assistant"
        for part in item["content"]
        if part.get("type") == "output_text"
    )
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


async def complete(body: dict, *, retry_format: bool = False) -> dict:
    if not OPENAI_KEY:
        raise HTTPException(503, "服务端尚未设置 OPENAI_API_KEY")
    if body.get("stream"):
        raise HTTPException(400, "此代理仅支持非流式响应")
    if len(json.dumps(body, ensure_ascii=False).encode()) > 256 * 1024:
        raise HTTPException(413, "请求过长，请缩短文本或对话记录")

    # LF_MODEL 也可在浏览器省略模型名称时选中 Astra。保留提示词中的 JSON 要求。
    astra = body.get("model") == "gpt-6.3-astra"
    if astra:
        body.pop("temperature", None)
        body.pop("response_format", None)

    used_responses = False
    url = f"{OPENAI_BASE}/chat/completions"
    headers = {"Authorization": f"Bearer {OPENAI_KEY}"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10)) as client:
            response = await client.post(url, headers=headers, json=body)
            rejected = rejection_reason(response)
            if (
                rejected == "endpoint" and astra and OPENAI_BASE == OFFICIAL_BASE
                and isinstance(body.get("messages"), list)
                and body.keys() <= {"model", "messages", "stream"}
            ):
                used_responses = True
                fallback = {"model": body["model"], "input": body["messages"], "store": False}
                response = await client.post(f"{OPENAI_BASE}/responses", headers=headers, json=fallback)
                rejected = rejection_reason(response)
            # /v1 的格式重试交给调用方处理，避免重复请求。
            elif retry_format and rejected == "response_format" and "response_format" in body:
                fallback = body.copy()
                del fallback["response_format"]
                response = await client.post(url, headers=headers, json=fallback)
                rejected = rejection_reason(response)
    except httpx.TimeoutException:
        raise HTTPException(504, "模型服务响应超时，请稍后重试") from None
    except httpx.RequestError:
        raise HTTPException(502, "无法连接模型服务，请检查服务地址和网络") from None

    if not response.is_success:
        # 上游错误正文可能包含密钥、用户输入等敏感信息。
        endpoint = "Responses" if used_responses else "Chat Completions"
        hints = {
            "temperature": "模型拒绝了 temperature 参数，请使用默认采样设置",
            "response_format": "模型拒绝了 response_format 参数，请移除此项后重试",
            "endpoint": f"请确认所选模型支持 {endpoint} 接口，并检查服务地址",
            "model": "请检查模型名称及当前 API 项目的模型访问权限",
        }
        messages = {
            400: "模型请求参数有误，请检查模型配置",
            401: "服务端的模型密钥无效",
            403: "服务端无权访问该模型",
            404: "请检查服务端的模型地址和名称",
            429: "模型服务限流或额度不足，请稍后重试",
        }
        status = response.status_code if response.is_error else 502
        retry_after = response.headers.get("Retry-After")
        raise HTTPException(
            status, hints.get(rejected) or messages.get(status, "模型服务请求失败"),
            headers={"Retry-After": retry_after} if retry_after else None,
        )
    try:
        data = response.json()
        if used_responses:
            data = responses_message(data)
        content = data["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError
        return data
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise HTTPException(502, "模型服务返回了无效的对话数据") from None


async def chat_json(schema: type[BaseModel], messages: list[dict], temperature=0.3):
    body = {
        "model": DEFAULT_MODEL,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }
    data = await complete(body, retry_format=True)
    content = data["choices"][0]["message"]["content"].strip()
    if content.startswith("```") and content.endswith("```"):
        content = content[3:-3].removeprefix("json").strip()
    try:
        return schema.model_validate_json(content)
    except ValidationError:
        raise HTTPException(502, "模型返回的内容格式不符合要求，请重试") from None


# -------- Endpoints --------
@app.post("/api/analyze")
async def analyze(req: TextReq) -> Analysis:
    return await chat_json(Analysis, [
        {"role": "system", "content": SYS_ANALYZE},
        {"role": "user", "content": f"TEXT:\n{req.text}"},
    ])


@app.post("/api/chat")
async def chat(req: ChatReq) -> ChatReply:
    messages = [{"role": "system", "content": SYS_ROLEPLAY.format(scene=req.scene)}]
    messages.extend(turn.model_dump() for turn in req.history[-10:])
    return await chat_json(ChatReply, messages, temperature=0.7)


@app.post("/api/rewrite")
async def rewrite(req: TextReq) -> Rewrite:
    return await chat_json(Rewrite, [
        {"role": "system", "content": SYS_REWRITER},
        {"role": "user", "content": req.text},
    ], temperature=0.8)


@app.post("/api/report")
async def report(req: ReportReq) -> Report:
    return await chat_json(Report, [
        {"role": "system", "content": SYS_REPORT},
        {"role": "user", "content": json.dumps(req.stats, ensure_ascii=False)},
    ])


@app.post("/v1/chat/completions")
async def passthrough(body: dict):
    body.setdefault("model", DEFAULT_MODEL)
    return await complete(body)


@app.get("/linguaflow.html", include_in_schema=False)
def frontend():
    return FileResponse(Path(__file__).with_name("linguaflow.html"))


@app.get("/")
def root():
    return {"ok": True, "model": DEFAULT_MODEL}
