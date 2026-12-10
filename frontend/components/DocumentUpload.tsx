"use client";

import { useRef, useState } from "react";
import { apiFetch } from "@/lib/api-client";
import type { DocumentRead } from "@/lib/types";

const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".md"];
const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

interface Props {
  workspaceId: string;
  onUploaded: (document: DocumentRead) => void;
}

export default function DocumentUpload({ workspaceId, onUploaded }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload(file: File) {
    setError(null);
    const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      setError("unsupported file type");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setError("file too large");
      return;
    }
    setBusy(true);
    try {
      const formData = new FormData();
      formData.append("file", file, file.name);
      const document = await apiFetch<DocumentRead>(`/workspaces/${workspaceId}/documents`, {
        method: "POST",
        formData,
      });
      onUploaded(document);
    } catch (err) {
      setError(err instanceof Error ? err.message : "upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <div
        className="rounded-2xl border border-dashed border-zinc-300 p-8 text-center dark:border-zinc-700"
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => event.preventDefault()}
        onDrop={(event) => {
          event.preventDefault();
          const file = event.dataTransfer.files?.[0];
          if (file) void upload(file);
        }}
      >
        <p className="text-sm text-zinc-600 dark:text-zinc-400">Drag &amp; drop files here or click to browse</p>
        <p className="mt-1 text-xs text-zinc-500">PDF, DOCX or MD up to 20MB</p>
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.docx,.md"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void upload(file);
            e.target.value = "";
          }}
        />
      </div>
      {busy ? <p className="text-sm">Uploading...</p> : null}
      {error ? <p className="text-sm text-red-600">{error}</p> : null}
    </div>
  );
}
