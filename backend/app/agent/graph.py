from langgraph.graph import END, START, StateGraph

from app.agent.nodes import (
    analyze_risks_opportunities_node,
    benchmark_competitors_node,
    collect_financials_node,
    rag_analyst_node,
    research_news_node,
    resolve_entity_node,
    synthesize_report_node,
)
from app.agent.state import FinAgentState


def build_research_graph():
    """Compile the 7-node FinAgent research workflow with parallel data gathering."""
    builder = StateGraph(FinAgentState)

    builder.add_node("resolve_entity", resolve_entity_node)
    builder.add_node("collect_financials", collect_financials_node)
    builder.add_node("rag_analyst", rag_analyst_node)
    builder.add_node("research_news", research_news_node)
    builder.add_node("benchmark_competitors", benchmark_competitors_node)
    builder.add_node("analyze_risks_opportunities", analyze_risks_opportunities_node)
    builder.add_node("synthesize_report", synthesize_report_node)

    # Step 1 -> Fan out to 4 parallel research branches
    builder.add_edge(START, "resolve_entity")
    builder.add_edge("resolve_entity", "collect_financials")
    builder.add_edge("resolve_entity", "rag_analyst")
    builder.add_edge("resolve_entity", "research_news")
    builder.add_edge("resolve_entity", "benchmark_competitors")

    # Join parallel branches into Risk & Opportunity analysis -> Final Synthesis
    builder.add_edge(
        ["collect_financials", "rag_analyst", "research_news", "benchmark_competitors"],
        "analyze_risks_opportunities",
    )
    builder.add_edge("analyze_risks_opportunities", "synthesize_report")
    builder.add_edge("synthesize_report", END)

    return builder.compile()


research_graph = build_research_graph()
