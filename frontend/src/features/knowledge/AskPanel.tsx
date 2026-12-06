import type { FormEvent, KeyboardEvent } from "react";

import { Button } from "../../components/ui/Button";
import { Card, CardBody, CardHeader } from "../../components/ui/Card";

const MAX_LENGTH = 500;

export function AskPanel({
  value,
  onChange,
  onSubmit,
  submitting,
  disabled,
  disabledReason,
  examples,
}: {
  value: string;
  onChange: (next: string) => void;
  onSubmit: (question: string) => void;
  submitting: boolean;
  disabled: boolean;
  disabledReason: string;
  examples: string[];
}) {
  const canSubmit = !submitting && !disabled && value.trim().length >= 3;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canSubmit) onSubmit(value);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && canSubmit) {
      event.preventDefault();
      onSubmit(value);
    }
  }

  return (
    <Card>
      <CardHeader
        title="Ask your documents"
        description="The answer is written only from retrieved excerpts, and every claim cites its source."
        action={
          <span className="font-mono text-[10px] uppercase tracking-wide text-taupe-500">
            {value.length}/{MAX_LENGTH}
          </span>
        }
      />
      <CardBody>
        <form onSubmit={handleSubmit} className="space-y-3">
          <label htmlFor="knowledge-question" className="sr-only">
            Question about the uploaded documents
          </label>
          <textarea
            id="knowledge-question"
            value={value}
            onChange={(event) => onChange(event.target.value.slice(0, MAX_LENGTH))}
            onKeyDown={handleKeyDown}
            rows={3}
            maxLength={MAX_LENGTH}
            placeholder="What does the refund policy say about manager approval?"
            className="w-full resize-y rounded-lg border border-beige-300 bg-ivory-50 px-3 py-2.5 text-sm leading-relaxed text-ink-800 placeholder:text-taupe-400 focus:border-bronze-400 focus:bg-surface focus:outline-none"
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[11px] text-taupe-500">
              {disabled
                ? disabledReason
                : "Ctrl + Enter to submit · answers without a supporting excerpt are refused."}
            </p>
            <Button type="submit" variant="primary" disabled={!canSubmit}>
              {submitting ? "Retrieving…" : "Ask the knowledge base"}
            </Button>
          </div>
        </form>

        <div className="mt-4 border-t border-beige-200/80 pt-3">
          <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-taupe-500">
            Example questions
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {examples.map((example) => (
              <button
                key={example}
                type="button"
                onClick={() => onChange(example)}
                disabled={disabled}
                className="rounded-full border border-beige-300 bg-ivory-50 px-2.5 py-1 text-[11px] text-taupe-600 transition-colors hover:border-bronze-300 hover:text-ink-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {example}
              </button>
            ))}
          </div>
        </div>
      </CardBody>
    </Card>
  );
}
