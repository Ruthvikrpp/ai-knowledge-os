"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api-client";
import type { DocumentRead } from "@/lib/types";

const ACTIVE_STATUSES = ["pending", "processing"];
const TERMINAL_STATUSES = ["completed", "failed"];

interface Props {
  workspaceId: string;
  documents: DocumentRead[];
  onChange: (documents: DocumentRead[]) => void;
  onDelete: (id: string) => void;
}

export default function DocumentList({ workspaceId, documents, onChange, onDelete }: Props) {
  const hasActive = documents.some((document) => ACTIVE_STATUSES.includes(document.status));
  const [refreshError, setRefreshError] = useState<string | null>(null);

  useEffect(() => {
    if (!hasActive) return;
    const interval = setInterval(async () => {
      try {
        const updated = await apiFetch<DocumentRead[]>(`/workspaces/${workspaceId}/documents`);
        onChange(updated);
        setRefreshError(null);
      } catch {
        setRefreshError("failed to refresh document status");
      }
    }, 3000);
    return () => clearInterval(interval);
  }, [hasActive, workspaceId, onChange]);

  return (
    <div className="flex flex-col gap-2">
      {refreshError ? <p className="text-sm text-red-600">{refreshError}</p> : null}
      {documents.length === 0 ? (
        <p className="text-sm text-zinc-600 dark:text-zinc-400">No documents yet. Upload one above.</p>
      ) : null}
      <ul className="flex flex-col gap-2">
      {documents.map((document) => (
        <li key={document.id} className="flex items-center justify-between rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
          <div className="flex flex-col">
            <span className="font-medium">{document.filename}</span>
            <span className="text-xs text-zinc-500">
              {document.content_type ?? "unknown type"} · {document.file_size ? `${Math.round((document.file_size / 1024) / 1024)}MB` : "unknown size"}
            </span>
            <span className="text-xs text-zinc-500">Uploaded {new Date(document.created_at).toLocaleString()}</span>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={`rounded-full px-3 py-1 text-xs font-medium ${
                TERMINAL_STATUSES.includes(document.status) ? "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300" : "bg-blue-100 text-blue-700"
              }`}
            >
              {document.status}
            </span>
            {document.status === "failed" && document.error ? (
              <span className="max-w-xs text-right text-xs text-red-600">{document.error}</span>
            ) : null}
            <button className="rounded-full border border-zinc-300 px-3 py-1 text-sm dark:border-zinc-700" type="button" onClick={() => onDelete(document.id)}>
              Delete
            </button>
          </div>
        </li>
      ))}
      </ul>
    </div>
  );
}
