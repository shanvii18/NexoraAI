"""
"Ask your catalogue": retrieval-augmented question answering over products.

Modules
    documents  product -> searchable text + numeric measures in base units
    filters    "under 30 kg" / "above 1 kW" -> numeric filters
    retrieval  BM25 keyword search, embedding search, reciprocal rank fusion,
               and a LangChain retriever wrapper
    agent      LangGraph workflow: plan -> retrieve -> answer -> check citations
    store      MongoDB-backed corpus and embedding cache for the live API
"""
