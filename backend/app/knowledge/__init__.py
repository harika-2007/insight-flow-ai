"""Document knowledge base (RAG): extraction, chunking, embeddings, retrieval.

The package is deliberately split by responsibility:

``extraction``  validates an upload and turns it into clean per-page text
``chunking``    cuts that text into overlapping, page-aware chunks
``embeddings``  provider-agnostic embedding interface and its backends
``vector_store`` Qdrant client and an in-process store for tests
``retrieval``   query embedding plus similarity search
``prompts``     the exact grounding instructions sent to the model

The service layer that sequences them lives in ``app.services.knowledge``.
"""
