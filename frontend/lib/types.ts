export interface User {
  id: string;
  email: string;
  display_name: string | null;
}

export interface Workspace {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentRead {
  id: string;
  workspace_id: string;
  uploaded_by: string;
  filename: string;
  content_type: string | null;
  file_size: number | null;
  storage_path: string;
  status: string;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  document_id: string;
  document_filename: string;
  chunk_id: string;
  chunk_index: number;
  page_number: number | null;
  score: number;
  excerpt: string;
}

export type Source = Citation;

export interface WorkspaceUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  requests: number;
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  document_filename: string;
  chunk_index: number;
  page_number: number | null;
  content: string;
  similarity_score: number;
  metadata: Record<string, unknown> | null;
}

export interface ChatResponse {
  answer: string;
  conversation_id: string;
  message_id: string;
  citations: Citation[];
  sources: Source[];
  usage: Record<string, number> | null;
}

export interface ConversationMessage {
  id: string;
  conversation_id: string;
  role: string;
  content: string;
  citations: Citation[] | null;
  usage: Record<string, number> | null;
  created_at: string;
}

export interface Conversation {
  id: string;
  workspace_id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ConversationMessage[];
}
