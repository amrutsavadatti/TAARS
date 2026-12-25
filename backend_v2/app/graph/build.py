"""The answer graph:

    load_context -> analyze -> research (one per part) -> compose -> finalize

To run it (astream with stream_mode="custom" gives the answer a piece at a time):

    await graph.ainvoke(
        {"session_id": ..., "question": ...},
        context=ChatContext(owner_id=..., sessions=...),
    )
"""

from langgraph.graph import END, START, StateGraph

from app.graph import nodes
from app.graph.state import ChatContext, ChatInput, ChatOutput, ChatState


def build_graph():
    builder = StateGraph(
        ChatState, context_schema=ChatContext, input_schema=ChatInput, output_schema=ChatOutput
    )
    builder.add_node("load_context", nodes.load_context)
    builder.add_node("analyze", nodes.analyze)
    builder.add_node("research", nodes.research)
    builder.add_node("compose", nodes.compose)
    builder.add_node("finalize", nodes.finalize)

    builder.add_edge(START, "load_context")
    builder.add_edge("load_context", "analyze")
    builder.add_conditional_edges("analyze", nodes.fan_out, ["research", "compose"])
    builder.add_edge("research", "compose")  # waits for every branch
    builder.add_edge("compose", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile()


graph = build_graph()
