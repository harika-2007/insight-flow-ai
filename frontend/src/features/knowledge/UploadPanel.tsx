import { useRef, useState } from "react";

import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";
import type { ApiError } from "../../lib/api/client";
import type { KnowledgeDocument } from "../../lib/api/types";
import { formatBytes, formatDateTime } from "../../lib/format";
import { KnowledgeError } from "./Feedback";
import { documentStatusMeta } from "./status";

const ACCEPT = ".pdf,.docx,.txt";
const ALLOWED = [".pdf", ".docx", ".txt"];

export function UploadPanel({
  onUpload,
  uploading,
  error,
  uploaded,
  maxBytes,
}: {
  onUpload: (file: File) => void;
  uploading: boolean;
  error: ApiError | null;
  uploaded: KnowledgeDocument | null;
  maxBytes: number;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  function handleFile(file: File | null) {
    setLocalError(null);
    if (!file) return;

    const name = file.name.toLowerCase();
    if (!ALLOWED.some((extension) => name.endsWith(extension))) {
      setLocalError("Only PDF, DOCX and TXT files are supported.");
      return;
    }
    if (file.size > maxBytes) {
      setLocalError(
        `This file is ${formatBytes(file.size)}; the limit is ${formatBytes(maxBytes)}.`,
      );
      return;
    }
    onUpload(file);
  }

  return (
    <Card>
      <CardHeader
        title="Add documents"
        description="PDF, DOCX or TXT. Text is extracted, chunked with overlap and embedded."
        action={
          <span className="font-mono text-[10px] uppercase tracking-wide text-taupe-500">
            max {formatBytes(maxBytes)}
          </span>
        }
      />
      <CardBody className="space-y-3">
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          className="sr-only"
          aria-label="Choose a document to upload"
          onChange={(event) => {
            handleFile(event.target.files?.[0] ?? null);
            event.target.value = "";
          }}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="primary"
            onClick={() => inputRef.current?.click()}
            disabled={uploading}
          >
            {uploading ? "Uploading and indexing…" : "Choose a file"}
          </Button>
          <span className="text-[11px] text-taupe-500">
            {uploading
              ? "Parsing, chunking and embedding the document."
              : "The same file uploaded twice is rejected by content checksum."}
          </span>
        </div>

        {localError ? (
          <p role="alert" className="text-[11px] font-medium text-terracotta-500">
            {localError}
          </p>
        ) : null}

        {error ? <KnowledgeError error={error} title="Upload rejected" /> : null}

        {uploaded ? (
          <div className="rounded-lg border border-beige-200 bg-ivory-50 px-3 py-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[11px] font-medium text-ink-800">{uploaded.filename}</p>
              <Badge tone={documentStatusMeta[uploaded.status].tone}>
                {documentStatusMeta[uploaded.status].label}
              </Badge>
            </div>
            <p className="mt-1 text-[10px] tabular-nums text-taupe-500">
              {formatBytes(uploaded.byte_size)} · {uploaded.page_count} page
              {uploaded.page_count === 1 ? "" : "s"} · {uploaded.chunk_count} chunk
              {uploaded.chunk_count === 1 ? "" : "s"} · {formatDateTime(uploaded.created_at)}
            </p>
            {uploaded.error_message ? (
              <p className="mt-1 text-[10px] leading-relaxed text-terracotta-500">
                {uploaded.error_message}
              </p>
            ) : null}
          </div>
        ) : null}
      </CardBody>
    </Card>
  );
}
