import re

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from typing import AsyncGenerator, List, Dict, Annotated
from typing_extensions import TypedDict

import memory as mem


MODEL = "qwen3:1.7b"
# Disable qwen3 "thinking" mode to prevent infinite loop
llm = ChatOllama(
    model=MODEL,
    temperature=0.7,
    extra_body={"options": {"num_predict": 2048}},
)


# ── LangGraph State ───────────────────────────────────────────
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


# ── Graph Node ────────────────────────────────────────────────
async def call_model(state: AgentState) -> AgentState:
    response = await llm.ainvoke(state["messages"])
    return {"messages": [response]}


# ── Build Graph ───────────────────────────────────────────────
def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)
    graph.add_node("agent", call_model)
    graph.set_entry_point("agent")
    graph.add_edge("agent", END)
    return graph.compile()


agent_graph = build_graph()


# ── Think-block filter ────────────────────────────────────────
def strip_think_blocks(text: str) -> str:
    """Remove <think>...</think> blocks from qwen3 output."""
    return re.sub(r"<think>[\s\S]*?</think>", "", text).strip()


# ── Public Streaming Interface ────────────────────────────────
async def stream_chat(
    messages: List[Dict[str, str]],
    system_prompt: str,
    user_id: str = "default_user",
) -> AsyncGenerator[str, None]:
    """Stream response tokens from the LangGraph agent."""

    # 1. Retrieve: Kullanıcının son mesajıyla ilgili anıları getir
    user_query = ""
    for m in reversed(messages):
        if m["role"] == "user":
            user_query = m["content"]
            break

    memories = []
    if user_query:
        memories = mem.search_memory(user_query, user_id=user_id)

    # 2. Inject: Anıları system prompt'a ekle
    memory_context = mem.format_memories_for_prompt(memories)
    enriched_prompt = system_prompt
    if memory_context:
        enriched_prompt = f"{system_prompt}\n\n{memory_context}"

    # Append instruction to disable thinking for qwen3
    enriched_prompt += "\n\n/no_think"

    # 3. Generate: LangGraph ile cevap üret
    lc_messages = [SystemMessage(content=enriched_prompt)]
    for m in messages:
        if m["role"] == "user":
            lc_messages.append(HumanMessage(content=m["content"]))
        elif m["role"] == "assistant":
            lc_messages.append(AIMessage(content=m["content"]))

    full_response = []
    inside_think = False
    think_buffer = ""

    async for event in agent_graph.astream_events(
        {"messages": lc_messages},
        version="v2",
    ):
        kind = event.get("event")
        if kind == "on_chat_model_stream":
            chunk = event["data"].get("chunk")
            if chunk and chunk.content:
                token = chunk.content

                # Filter out <think>...</think> blocks in streaming
                if inside_think:
                    think_buffer += token
                    if "</think>" in think_buffer:
                        # Think block ended, extract any content after </think>
                        after = think_buffer.split("</think>", 1)[1]
                        inside_think = False
                        think_buffer = ""
                        if after:
                            full_response.append(after)
                            yield after
                    continue

                if "<think>" in token:
                    # Think block starting
                    before = token.split("<think>", 1)[0]
                    remainder = token.split("<think>", 1)[1]
                    if before:
                        full_response.append(before)
                        yield before
                    if "</think>" in remainder:
                        after = remainder.split("</think>", 1)[1]
                        if after:
                            full_response.append(after)
                            yield after
                    else:
                        inside_think = True
                        think_buffer = remainder
                    continue

                full_response.append(token)
                yield token

    # 4. Store: Konuşma tamamlandıktan sonra yeni anılar kaydet
    if user_query and full_response:
        assistant_response = "".join(full_response)
        # Clean any remaining think blocks
        assistant_response = strip_think_blocks(assistant_response)
        if assistant_response:
            conversation_to_store = [
                {"role": "user", "content": user_query},
                {"role": "assistant", "content": assistant_response},
            ]
            mem.add_memory(conversation_to_store, user_id=user_id)
