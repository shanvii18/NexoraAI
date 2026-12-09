"""
Catalogue agent: an LLM that answers multi-step questions by calling tools.

RAG (app/rag) answers "find me X" questions from retrieved text. It cannot
count, group or check a status across the whole catalogue. The agent can:
the model decides which tool to call next, and every tool is plain Python
over the stored products, so counts and comparisons are exact.

    tools.py  the tools (search, get, count, list, compare, final_answer)
    graph.py  the LangGraph loop: model -> tools -> model ... -> finish
"""
