import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Optional


CONVERSATIONS_DIR = Path("conversations")
SYSTEM_PROMPT_FILE = Path("system_prompt.txt")
DEFAULT_SYSTEM_PROMPT = """Sen yardımcı, zeki ve nazik bir AI asistanısın. Kullanıcıların sorularına net, doğru ve kapsamlı yanıtlar verirsin. Türkçe konuşanlara Türkçe, İngilizce konuşanlara İngilizce yanıt verirsin."""


def _ensure_dirs():
    CONVERSATIONS_DIR.mkdir(exist_ok=True)


def get_system_prompt() -> str:
    if SYSTEM_PROMPT_FILE.exists():
        return SYSTEM_PROMPT_FILE.read_text(encoding="utf-8")
    return DEFAULT_SYSTEM_PROMPT


def save_system_prompt(prompt: str):
    SYSTEM_PROMPT_FILE.write_text(prompt, encoding="utf-8")


def list_conversations() -> List[dict]:
    _ensure_dirs()
    conversations = []
    for f in sorted(CONVERSATIONS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            conversations.append({
                "id": data["id"],
                "title": data.get("title", "Yeni Konuşma"),
                "created_at": data.get("created_at", ""),
                "updated_at": data.get("updated_at", ""),
                "message_count": len(data.get("messages", [])),
            })
        except Exception:
            continue
    return conversations


def create_conversation(title: str = "Yeni Konuşma") -> dict:
    _ensure_dirs()
    conv_id = str(uuid.uuid4())
    now = datetime.now().isoformat()
    data = {
        "id": conv_id,
        "title": title,
        "created_at": now,
        "updated_at": now,
        "messages": [],
    }
    _save_conversation(data)
    return data


def get_conversation(conv_id: str) -> Optional[dict]:
    _ensure_dirs()
    path = CONVERSATIONS_DIR / f"{conv_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def add_message(conv_id: str, role: str, content: str) -> Optional[dict]:
    data = get_conversation(conv_id)
    if data is None:
        return None
    message = {
        "id": str(uuid.uuid4()),
        "role": role,
        "content": content,
        "timestamp": datetime.now().isoformat(),
    }
    data["messages"].append(message)
    data["updated_at"] = datetime.now().isoformat()

    # Auto-title: first user message (truncated)
    if role == "user" and data["title"] == "Yeni Konuşma":
        data["title"] = content[:50] + ("…" if len(content) > 50 else "")

    _save_conversation(data)
    return message


def delete_conversation(conv_id: str) -> bool:
    path = CONVERSATIONS_DIR / f"{conv_id}.json"
    if not path.exists():
        return False
    path.unlink()
    return True


def _save_conversation(data: dict):
    path = CONVERSATIONS_DIR / f"{data['id']}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
