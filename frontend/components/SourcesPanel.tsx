"use client";

import type { Source } from "@/lib/types";

export default function SourcesPanel({ sources }: { sources: Source[] | null }) {
  if (!sources || sources.length === 0) {
    return <p className="text-sm text-zinc-600 dark:text-zinc-400">No sources yet. Ask a question to see citations.</p>;
  }

  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-sm font-semibold">Sources &amp; Citations</h3>
      <ul className="flex flex-col gap-2">
        {sources.map((source, index) => (
          <li key={source.chunk_id ?? index} className="rounded-xl border border-zinc-200 p-3 text-sm dark:border-zinc-800">
            <p className="font-medium">{source.document_filename}</p>
            <p className="text-xs text-zinc-500">
              {source.page_number !== null ? `Page ${source.page_number}` : "No page"} · score {source.score.toFixed(3)}
            </p>
            <p className="mt-1 text-zinc-700 dark:text-zinc-300">{source.excerpt}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
