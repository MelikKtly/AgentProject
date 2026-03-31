from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from typing import AsyncGenerator, List, Dict, Annotated
from typing_extensions import TypedDict


MODEL = "qwen3:1.7b"
llm = ChatOllama(model=MODEL, temperature=0.7)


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


# ── Public Streaming Interface ────────────────────────────────
async def stream_chat(
    messages: List[Dict[str, str]],
    system_prompt: str,
) -> AsyncGenerator[str, None]:
    """Stream response tokens from the LangGraph agent."""
    lc_messages = [SystemMessage(content=system_prompt)]
    for m in messages:
        if m["role"] == "user":
            lc_messages.append(HumanMessage(content=m["content"]))
        elif m["role"] == "assistant":
            lc_messages.append(AIMessage(content=m["content"]))

    async for event in agent_graph.astream_events(
        {"messages": lc_messages},
        version="v2",
    ):
        kind = event.get("event")
        if kind == "on_chat_model_stream":
            chunk = event["data"].get("chunk")
            if chunk and chunk.content:
                yield chunk.content
