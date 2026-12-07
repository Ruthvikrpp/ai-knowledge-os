"use client";

import { useEffect, useRef, type FormEvent } from "react";
import type { Conversation, Source } from "@/lib/types";
import SourcesPanel from "@/components/SourcesPanel";

interface Props {
  conversation: Conversation | null;
  sources: Source[] | null;
  busy: boolean;
  error: string | null;
  onSend: (query: string) => Promise<void>;
}

export default function ChatThread({ conversation, sources, busy, error, onSend }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);
  const messages = conversation?.messages ?? [];
  const lastMessage = messages[messages.length - 1];
  const showTyping = busy && (!lastMessage || lastMessage.role !== "assistant");

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, conversation?.id]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const input = form.elements.namedItem("query") as HTMLInputElement;
    const query = input.value.trim();
    if (!query) return;
    await onSend(query);
    input.value = "";
  }

  return (
    <div className="flex flex-1 flex-col gap-4">
      <div className="flex flex-1 flex-col gap-4 overflow-y-auto rounded-2xl border border-zinc-200 p-4 dark:border-zinc-800">
        {messages.length === 0 ? (
          <p className="text-sm text-zinc-600 dark:text-zinc-400">Ask a question about your documents.</p>
        ) : null}
        {messages.map((message) => (
          <div key={message.id} className={`flex flex-col gap-2 ${message.role === "user" ? "items-end" : "items-start"}`}>
            <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm ${message.role === "user" ? "bg-zinc-900 text-white" : "bg-zinc-100 dark:bg-zinc-800"}`}>
              {message.content}
            </div>
            {message.role === "assistant" && message.citations && message.citations.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {message.citations.map((citation, index) => (
                  <span key={`${citation.chunk_id}-${index}`} className="rounded-full border border-zinc-300 px-3 py-1 text-xs dark:border-zinc-700">
                    [Source {index + 1}] {citation.document_filename}
                    {citation.page_number !== null ? `, p. ${citation.page_number}` : ""}
                  </span>
                ))}
              </div>
            ) : null}
          </div>
        ))}
        {showTyping ? (
          <div className="flex flex-col items-start">
            <div className="max-w-[80%] rounded-2xl px-4 py-3 text-sm bg-zinc-100 dark:bg-zinc-800">Thinking...</div>
          </div>
        ) : null}
        <div ref={bottomRef} />
      </div>
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
      <form className="flex gap-2" onSubmit={onSubmit}>
        <input
          name="query"
          className="flex-1 rounded-full border border-zinc-300 px-4 py-2 dark:border-zinc-700"
          placeholder="Ask a question..."
          disabled={busy}
        />
        <button className="rounded-full bg-zinc-900 px-5 py-2 text-sm font-medium text-white disabled:opacity-50" type="submit" disabled={busy}>
          {busy ? "Thinking..." : "Send"}
        </button>
      </form>
      <SourcesPanel sources={sources} />
    </div>
  );
}
