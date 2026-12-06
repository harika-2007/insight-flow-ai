# ADR-0010 — Retrieval-augmented knowledge base with enforced citations

**Status:** accepted (Milestone 3)
**Date:** 2026-12-06

## Context

The platform could answer questions about structured business data (Milestone 2)
but had no way to use the documents a company actually runs on: policies,
handbooks, supplier terms, support playbooks. The requirement for this milestone
was a RAG pipeline whose answers are grounded in uploaded files and whose
citations are always true — a citation must never name a document, page or quote
that does not exist.

## Decision

### Pipeline

`upload → validate → extract → clean → chunk → embed → store → retrieve → answer`

Each stage is a module in `app/knowledge/` with a narrow interface, and
`app/services/knowledge.py` sequences them. Uploads are processed inline: the
response always describes a stored row, so a failure after the row exists is
visible as `status: failed` with its reason.

### Storage split

PostgreSQL owns document identity and state (`knowledge_documents`: filename,
content type, byte size, SHA-256 checksum, status, page/chunk/character counts,
embedding provider and model, error code) and the question history
(`knowledge_query_history`). Qdrant owns the vectors and the chunk text used for
retrieval. Chunk text is not duplicated in PostgreSQL: the vector payload is the
single copy, and citations are rendered from it.

### Vector store

Qdrant is called over its REST API with `httpx`, mirroring the LLM provider
decision (ADR-0003): five endpoints, explicit timeouts and error translation, and
testable against `httpx.MockTransport`. An in-process cosine store is used when
`QDRANT_URL` is unset; it is never presented as persistent (the API reports
`backend: "memory"`, `persistent: false`, and the UI says vectors are lost on
restart).

### Embeddings

`EmbeddingProvider` is a protocol with two backends:

- `GeminiEmbeddingProvider` — Gemini `embedContent`/`batchEmbedContents` with
  `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY` task types and the key in a header.
- `LocalHashEmbeddingProvider` — deterministic hashing of word unigrams and
  bigrams, no network, no credential.

Without a Gemini key the lexical backend keeps the pipeline runnable, and every
response states which backend produced the vectors (`embedding_provider`), so a
word-matching index is never described as semantic. Gemini is the default and is
used whenever a credential exists.

### Citation enforcement

The prompt asks for `{answer, citations: [numbers], grounded}`. The service then:

1. keeps only numbers in `1..len(retrieved_chunks)`;
2. rebuilds every citation from the stored chunk (document id, name, page,
   chunk index, similarity, verbatim excerpt);
3. drops all citations when the model claims `grounded: false`, and reports
   `status: insufficient_sources` instead of a grounded answer.

The model's own document names, pages and quotes are never used. Because the
model only ever sees retrieved chunks, an unsupported question cannot be
"answered" from general knowledge: it is reported as insufficient sources.

When retrieval returns nothing above the similarity threshold, the model is not
called at all (`status: no_sources`). This removes the main hallucination path
rather than trusting the prompt to avoid it.

### Integrity and abuse controls

- Extension allow-list, size cap enforced while streaming (`413`), magic-byte
  checks (`%PDF-`, DOCX zip with `word/document.xml`), zip-expansion cap, NUL-byte
  rejection for text, basename-only filenames.
- SHA-256 checksum with a unique index: the same bytes uploaded twice are `409`
  and the existing document id is returned.
- Chunks never cross a page boundary, so a page citation is always accurate.
- Empty or unreadable documents are rejected with `422` and leave no row.

## Consequences

- Adding a second answering model or embedding provider means one class and one
  factory branch; no call site changes.
- A dimension change requires a new collection (`VectorStoreError` explains this
  rather than silently mixing vector sizes).
- Uploads are synchronous. That keeps status honest and the API simple; large
  corpora would move to a worker and reuse the same `processing` status.
- Deleting a document removes its vectors first, then its row; a vector-store
  outage does not leave an undeletable document.
- Retrieval quality with the lexical fallback is word-overlap, not semantic; the
  UI labels it, and switching to Gemini embeddings plus re-indexing changes it
  without a code change.

## Alternatives rejected

- **LangChain loaders and splitters.** A framework for four parsers and a
  character-window splitter would hide the boundary rules that citations depend
  on, and add a large dependency.
- **Storing chunk text in PostgreSQL as well.** Two copies of the same text drift;
  the vector payload is enough and is fetched with the search result.
- **Trusting the model's citations.** It can produce a plausible page number for
  a document that does not contain it. Rebuilding citations from chunks makes
  that impossible.
- **Answering when nothing is retrieved.** Produces confident, uncited text; the
  milestone requires the opposite behaviour.
