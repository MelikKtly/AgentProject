"""
Mem0 Memory Layer — Agent hafıza modülü

Tüm mem0 işlemlerini sarar. Ollama LLM + Ollama Embedder + ChromaDB
ile tamamen lokal çalışır.
"""

import logging
from typing import List, Dict, Optional

from mem0 import Memory

logger = logging.getLogger(__name__)

# ── Mem0 Configuration ────────────────────────────────────────
MEM0_CONFIG = {
    "vector_store": {
        "provider": "chroma",
        "config": {
            "collection_name": "agent_memories",
            "path": "./chroma_db",
        },
    },
    "llm": {
        "provider": "ollama",
        "config": {
            "model": "qwen3:1.7b",
            "ollama_base_url": "http://localhost:11434",
            "temperature": 0,
            "max_tokens": 2000,
        },
    },
    "embedder": {
        "provider": "ollama",
        "config": {
            "model": "nomic-embed-text:latest",
            "ollama_base_url": "http://localhost:11434",
        },
    },
}

# ── Singleton Memory Instance ─────────────────────────────────
_memory: Optional[Memory] = None


def _get_memory() -> Memory:
    """Lazy-init the Memory instance."""
    global _memory
    if _memory is None:
        logger.info("Mem0 başlatılıyor (ChromaDB + Ollama)…")
        _memory = Memory.from_config(MEM0_CONFIG)
        logger.info("Mem0 hazır.")
    return _memory


# ── Public API ────────────────────────────────────────────────

def add_memory(messages: List[Dict[str, str]], user_id: str = "default_user") -> dict:
    """
    Konuşma mesajlarından önemli bilgileri çıkarıp hafızaya kaydet.

    Args:
        messages: [{"role": "user"|"assistant", "content": "..."}]
        user_id: Kullanıcı kimliği
    Returns:
        mem0 add() sonucu
    """
    try:
        m = _get_memory()
        result = m.add(messages, user_id=user_id)
        logger.info(f"Hafızaya kaydedildi: user={user_id}")
        return result
    except Exception as e:
        logger.error(f"Hafızaya kaydetme hatası: {e}")
        return {"error": str(e)}


def search_memory(query: str, user_id: str = "default_user", limit: int = 5) -> List[dict]:
    """
    Sorguya göre alakalı anıları getir.

    Args:
        query: Arama sorgusu
        user_id: Kullanıcı kimliği
        limit: Maksimum sonuç sayısı
    Returns:
        Alakalı anılar listesi
    """
    try:
        m = _get_memory()
        results = m.search(query, limit=limit, filters={"user_id": user_id})
        # mem0 returns {"results": [...]} or a list directly depending on version
        if isinstance(results, dict) and "results" in results:
            return results["results"]
        if isinstance(results, list):
            return results
        return []
    except Exception as e:
        logger.error(f"Hafıza arama hatası: {e}")
        return []


def get_all_memories(user_id: str = "default_user") -> List[dict]:
    """Kullanıcının tüm anılarını getir."""
    try:
        m = _get_memory()
        result = m.get_all(filters={"user_id": user_id})
        # Normalize response format
        if isinstance(result, dict) and "results" in result:
            return result["results"]
        if isinstance(result, list):
            return result
        return []
    except Exception as e:
        logger.error(f"Tüm anıları getirme hatası: {e}")
        return []


def delete_memory(memory_id: str) -> bool:
    """Belirli bir anıyı sil."""
    try:
        m = _get_memory()
        m.delete(memory_id)
        logger.info(f"Anı silindi: {memory_id}")
        return True
    except Exception as e:
        logger.error(f"Anı silme hatası: {e}")
        return False


def format_memories_for_prompt(memories: List[dict]) -> str:
    """
    Anıları system prompt'a enjekte edilecek formata dönüştür.

    Returns:
        Formatlanmış string veya boş string
    """
    if not memories:
        return ""

    lines = ["📝 Kullanıcı Hakkında Bilinen Bilgiler:"]
    for mem in memories:
        text = mem.get("memory", "") or mem.get("text", "")
        if text:
            lines.append(f"  • {text}")

    return "\n".join(lines)
