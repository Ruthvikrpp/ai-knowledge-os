"use client";

import type { Conversation } from "@/lib/types";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  onSelect: (id: string | null) => void;
  onDelete: (id: string) => void;
}

export default function ChatSidebar({ conversations, activeId, onSelect, onDelete }: Props) {
  return (
    <aside className="flex w-64 flex-col gap-2 border-r border-zinc-200 p-4 dark:border-zinc-800">
      <button
        className="rounded-full bg-zinc-900 px-4 py-2 text-sm font-medium text-white"
        type="button"
        onClick={() => onSelect(null)}
      >
        New chat
      </button>
      <ul className="flex flex-col gap-1 overflow-y-auto">
        {conversations.length === 0 ? (
          <li className="text-sm text-zinc-600 dark:text-zinc-400">No conversations yet.</li>
        ) : null}
        {conversations.map((conversation) => (
          <li key={conversation.id} className="flex items-center justify-between gap-2">
            <button
              className={`flex-1 rounded-lg px-3 py-2 text-left text-sm ${conversation.id === activeId ? "bg-zinc-200 dark:bg-zinc-800" : "hover:bg-zinc-100 dark:hover:bg-zinc-900"}`}
              type="button"
              onClick={() => onSelect(conversation.id)}
            >
              {conversation.title}
            </button>
            <button
              className="rounded-full border border-zinc-300 px-2 py-1 text-xs dark:border-zinc-700"
              type="button"
              onClick={() => onDelete(conversation.id)}
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}
