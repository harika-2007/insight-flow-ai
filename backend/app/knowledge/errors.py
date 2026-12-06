"""Knowledge-base failures, expressed in the platform's error envelope.

Upload problems are separated by what the client can do about them:

* ``415`` unsupported file type - the request may be retried with a PDF, DOCX or TXT
* ``413`` file too large        - the file must be shrunk
* ``409`` duplicate            - the content is already indexed
* ``422`` empty/unreadable     - the file has no usable text
* ``503`` vector store         - the deployment is missing its Qdrant endpoint
* ``502`` embedding provider   - the provider failed after a retry
"""

from __future__ import annotations

from fastapi import status

from app.core.errors import AppError


class UnsupportedFileTypeError(AppError):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    code = "unsupported_file_type"
    message = "Only PDF, DOCX and TXT documents can be uploaded."


class FileTooLargeError(AppError):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "file_too_large"
    message = "The uploaded file exceeds the configured size limit."


class EmptyDocumentError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "empty_document"
    message = "The document contains no extractable text."


class DocumentExtractionError(AppError):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "document_extraction_failed"
    message = "The document could not be read."


class DuplicateDocumentError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "duplicate_document"
    message = "A document with identical content has already been uploaded."


class EmbeddingProviderError(AppError):
    status_code = status.HTTP_502_BAD_GATEWAY
    code = "embedding_provider_error"
    message = "The embedding provider did not return usable vectors."


class VectorStoreNotConfiguredError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "vector_store_not_configured"
    message = (
        "No vector store is configured, so the knowledge base is disabled. "
        "Set QDRANT_URL on the backend to enable it."
    )


class VectorStoreError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "vector_store_unavailable"
    message = "The vector store could not be reached."


class KnowledgeIngestionError(AppError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    code = "knowledge_ingestion_failed"
    message = "The document could not be indexed."
