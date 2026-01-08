from __future__ import annotations

import uuid
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from .deps import auth_guard
from app.core.config import settings

router = APIRouter(prefix="/agents", tags=["agents"])

# In-memory store (MVP). Reseta quando reinicia o container.
# Estrutura: { user_email: { thread_id: [ {"role": "...", "content": "..."} ] } }
_STORE: dict[str, dict[str, list[dict[str, str]]]] = {}

SYSTEM_PROMPT = """Você é o Orkio, um copiloto operacional para a plataforma PATROAI.
Responda de forma objetiva, prática e com passos claros quando necessário.
Se faltar contexto, faça 1 pergunta curta e siga com uma sugestão inicial.
"""

class ThreadOut(BaseModel):
    thread_id: str

class MessageIn(BaseModel):
    thread_id: str
    content: str

class MessageOut(BaseModel):
    ok: bool
    answer: str | None = None

def _get_user(payload: dict) -> str:
    return str(payload.get("sub") or "anonymous")

def _ensure_thread(user: str, thread_id: str) -> list[dict[str, str]]:
    user_threads = _STORE.setdefault(user, {})
    msgs = user_threads.get(thread_id)
    if msgs is None:
        raise HTTPException(status_code=404, detail="Thread not found")
    return msgs

def _openai_chat(messages: list[dict[str, str]]) -> str:
    # Se não tiver chave, devolve resposta mock para não travar o MVP.
    if not settings.OPENAI_API_KEY:
        return "OPENAI_API_KEY não configurada. (Resposta MVP)"
    headers = {
        "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    # Monta payload no formato Chat Completions
    payload = {
        "model": settings.OPENAI_MODEL or "gpt-4o-mini",
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages[-20:],
        "temperature": 0.4,
    }

    with httpx.Client(timeout=60) as c:
        r = c.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
        if r.status_code >= 400:
            raise HTTPException(status_code=502, detail=f"OpenAI error: {r.status_code} {r.text[:500]}")
        data = r.json()
        try:
            return data["choices"][0]["message"]["content"]
        except Exception:
            return str(data)[:800]

@router.post("/threads", response_model=ThreadOut)
def create_thread(payload: dict = Depends(auth_guard)):
    user = _get_user(payload)
    thread_id = str(uuid.uuid4())
    _STORE.setdefault(user, {})[thread_id] = []
    return {"thread_id": thread_id}

@router.post("/messages", response_model=MessageOut)
def send_message(b: MessageIn, payload: dict = Depends(auth_guard)):
    user = _get_user(payload)
    msgs = _ensure_thread(user, b.thread_id)

    if not b.content or not b.content.strip():
        raise HTTPException(status_code=400, detail="Empty message")

    # salva msg do usuário
    msgs.append({"role": "user", "content": b.content.strip()})

    # chama OpenAI e salva resposta
    answer = _openai_chat(msgs)
    msgs.append({"role": "assistant", "content": answer})

    return {"ok": True, "answer": answer}
