"use client";

import { useState } from "react";
import { apiFetch } from "@/lib/api-client";
import type { Workspace } from "@/lib/types";

interface Props {
  workspaces: Workspace[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onCreate: (workspace: Workspace) => void;
  onRename?: (workspace: Workspace) => void;
  onDelete?: (id: string) => void;
}

export default function WorkspaceSwitcher({ workspaces, activeId, onSelect, onCreate, onRename, onDelete }: Props) {
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [renaming, setRenaming] = useState(false);
  const [savingRename, setSavingRename] = useState(false);
  const [renameValue, setRenameValue] = useState("");

  const activeWorkspace = workspaces.find((workspace) => workspace.id === activeId) ?? null;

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

  async function handleRename() {
    const trimmed = renameValue.trim();
    if (!trimmed || !activeWorkspace || savingRename) return;
    setSavingRename(true);
    setError(null);
    try {
      const updated = await apiFetch<Workspace>(`/workspaces/${activeWorkspace.id}`, { method: "PATCH", body: { name: trimmed } });
      onRename?.(updated);
      setRenaming(false);
      setRenameValue("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "failed to rename workspace");
    } finally {
      setSavingRename(false);
    }
  }

  async function handleDelete() {
    if (!activeWorkspace) return;
    const confirmed = window.confirm(`Delete workspace "${activeWorkspace.name}"? This permanently deletes its documents and conversations.`);
    if (!confirmed) return;
    setError(null);
    try {
      await apiFetch(`/workspaces/${activeWorkspace.id}`, { method: "DELETE" });
      onDelete?.(activeWorkspace.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "failed to delete workspace");
    }
  }

  return (
    <div className="flex flex-col gap-2">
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
      {activeWorkspace ? (
        <div className="flex items-center gap-2">
          {renaming ? (
            <>
              <input
                className="w-56 rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700"
                value={renameValue}
                onChange={(e) => setRenameValue(e.target.value)}
                placeholder="Workspace name"
              />
              <button
                className="rounded-full bg-zinc-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
                type="button"
                onClick={handleRename}
                disabled={savingRename || !renameValue.trim()}
              >
                {savingRename ? "Saving..." : "Save"}
              </button>
              <button
                className="rounded-full border border-zinc-300 px-4 py-2 text-sm font-medium dark:border-zinc-700"
                type="button"
                onClick={() => {
                  setRenaming(false);
                  setRenameValue("");
                }}
              >
                Cancel
              </button>
            </>
          ) : (
            <button
              className="rounded-full border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700"
              type="button"
              onClick={() => {
                setRenaming(true);
                setRenameValue(activeWorkspace.name);
              }}
            >
              Rename
            </button>
          )}
          <button
            className="rounded-full border border-red-300 px-3 py-1.5 text-sm text-red-700 dark:border-red-900 dark:text-red-400"
            type="button"
            onClick={handleDelete}
          >
            Delete
          </button>
        </div>
      ) : null}
      {error ? <p className="text-sm text-red-600 dark:text-red-400">{error}</p> : null}
    </div>
  );
}
