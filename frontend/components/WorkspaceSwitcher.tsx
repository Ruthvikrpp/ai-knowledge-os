"use client";

import { useState } from "react";
import { apiFetch } from "@/lib/api-client";
import type { Workspace } from "@/lib/types";

interface Props {
  workspaces: Workspace[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onCreate: (workspace: Workspace) => void;
}

export default function WorkspaceSwitcher({ workspaces, activeId, onSelect, onCreate }: Props) {
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function handleCreate() {
    const trimmed = name.trim();
    if (!trimmed || creating) return;
    setCreating(true);
    setError(null);
    try {
      const created = await apiFetch<Workspace>("/workspaces", { method: "POST", body: { name: trimmed } });
      onCreate(created);
      setName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "failed to create workspace");
    } finally {
      setCreating(false);
    }
  }

  return (
    <>
      <div className="flex items-center gap-2">
        <select
          className="rounded-lg border border-zinc-300 px-3 py-2 dark:border-zinc-700"
          value={activeId ?? ""}
          onChange={(e) => onSelect(e.target.value)}
        >
          {workspaces.length === 0 ? <option value="">No workspaces</option> : null}
          {workspaces.map((workspace) => (
            <option key={workspace.id} value={workspace.id}>
              {workspace.name}
            </option>
          ))}
        </select>
        <input
          className="w-56 rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700"
          placeholder="New workspace name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button
          className="rounded-full bg-zinc-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          type="button"
          onClick={handleCreate}
          disabled={creating || !name.trim()}
        >
          {creating ? "Creating..." : "Create"}
        </button>
      </div>
      {error ? <p className="text-sm text-red-600 dark:text-red-400">{error}</p> : null}
    </>
  );
}
