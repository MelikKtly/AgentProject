import asyncio
import json
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import storage
import agent
import memory as mem

app = FastAPI(title="Agent Chat UI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


# ─── Models ────────────────────────────────────────────────────────────────────

class NewConversationRequest(BaseModel):
    title: Optional[str] = "Yeni Konuşma"


class ChatRequest(BaseModel):
    conversation_id: str
    message: str


class SystemPromptRequest(BaseModel):
    prompt: str


# ─── Routes ────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    with open("static/index.html", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/api/conversations")
async def get_conversations():
    return storage.list_conversations()


@app.post("/api/conversations")
async def new_conversation(req: NewConversationRequest):
    return storage.create_conversation(req.title)


@app.delete("/api/conversations/{conv_id}")
async def delete_conversation(conv_id: str):
    ok = storage.delete_conversation(conv_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Konuşma bulunamadı")
    return {"ok": True}


@app.get("/api/conversations/{conv_id}/messages")
async def get_messages(conv_id: str):
    conv = storage.get_conversation(conv_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Konuşma bulunamadı")
    return conv["messages"]


@app.post("/api/chat")
async def chat(req: ChatRequest):
    conv = storage.get_conversation(req.conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Konuşma bulunamadı")

    # Save user message
    storage.add_message(req.conversation_id, "user", req.message)

    # Refresh conv to get history
    conv = storage.get_conversation(req.conversation_id)
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in conv["messages"]
    ]
    system_prompt = storage.get_system_prompt()

    full_response = []

    async def event_stream():
        async for chunk in agent.stream_chat(history, system_prompt, user_id="default_user"):
            full_response.append(chunk)
            data = json.dumps({"chunk": chunk}, ensure_ascii=False)
            yield f"data: {data}\n\n"

        # Save final assistant message
        complete = "".join(full_response)
        storage.add_message(req.conversation_id, "assistant", complete)

        # Send updated conversation title
        updated = storage.get_conversation(req.conversation_id)
        title_data = json.dumps({"title": updated["title"]}, ensure_ascii=False)
        yield f"data: {title_data}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/system-prompt")
async def get_system_prompt():
    return {"prompt": storage.get_system_prompt()}


@app.put("/api/system-prompt")
async def update_system_prompt(req: SystemPromptRequest):
    storage.save_system_prompt(req.prompt)
    return {"ok": True}


# ─── Memory Endpoints ──────────────────────────────────────────────────────────

@app.get("/api/memories")
async def get_memories():
    """Tüm anıları getir."""
    memories = mem.get_all_memories(user_id="default_user")
    return {"memories": memories}


@app.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: str):
    """Belirli bir anıyı sil."""
    ok = mem.delete_memory(memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Anı bulunamadı veya silinemedi")
    return {"ok": True}
