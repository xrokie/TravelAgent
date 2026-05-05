import { apiClient } from "./client";

export interface ChatRequestPayload {
  session_id: string;
  user_id: string;
  user_input: string;
  user_name?: string;
  user_city_id?: string;
  travel_date_range?: string;
  start_coordinates?: string;
  city?: string;
  model_name?: string | null;
}

export interface ChatResponsePayload {
  session_id: string;
  response: string;
  metrics: Record<string, unknown>;
  tool_trace: ToolTraceItem[];
  memory_hits: MemoryHit[];
}

export interface ToolTraceItem {
  id: string;
  round: number;
  name: string;
  arguments: Record<string, unknown>;
  status: string;
  latency_ms: number;
  result_preview: string;
  error?: string | null;
}

export interface MemoryHit {
  id: number;
  category: string;
  content: string;
  score: number;
}

export async function sendChat(
  payload: ChatRequestPayload
): Promise<ChatResponsePayload> {
  return apiClient.post<ChatResponsePayload>("/chat", payload);
}

export interface BackendSession {
  id: string;
  user_id: string;
  title: string;
  city?: string | null;
  date_range?: string | null;
  model_id: string;
  created_at: number;
  updated_at: number;
  message_count: number;
}

export interface BackendMessage {
  id: string;
  session_id: string;
  user_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: number;
  metadata?: Record<string, unknown>;
}

export async function listSessions(userId: string) {
  return apiClient.get<{ sessions: BackendSession[] }>(
    `/sessions?user_id=${encodeURIComponent(userId)}`
  );
}

export async function createBackendSession(payload: {
  user_id: string;
  title?: string;
  city?: string;
  date_range?: string;
  model_id?: string;
}) {
  return apiClient.post<{ session_id: string }>("/sessions", payload);
}

export async function deleteBackendSession(userId: string, sessionId: string) {
  return apiClient.delete<{ status: string }>(
    `/sessions/${encodeURIComponent(sessionId)}?user_id=${encodeURIComponent(userId)}`
  );
}

export async function listMessages(userId: string, sessionId: string) {
  return apiClient.get<{ messages: BackendMessage[] }>(
    `/sessions/${encodeURIComponent(sessionId)}/messages?user_id=${encodeURIComponent(userId)}`
  );
}

export async function listMemories(userId: string, sessionId?: string) {
  const qs = new URLSearchParams({ user_id: userId });
  if (sessionId) qs.set("session_id", sessionId);
  return apiClient.get<{ memories: Array<MemoryHit & { session_id?: string | null }> }>(
    `/memories?${qs.toString()}`
  );
}

export async function listToolStatus() {
  return apiClient.get<{
    tools: Array<{ name: string; description: string; configured: boolean; status: string }>;
  }>("/tools/status");
}

export async function getDependencyHealth() {
  return apiClient.get<Record<string, unknown>>("/health/dependencies");
}
