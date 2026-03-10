import { apiClient } from "./client";

export interface ChatRequestPayload {
  session_id: string;
  user_input: string;
  user_name?: string;
  user_city_id?: string;
  travel_date_range?: string;
  start_coordinates?: string;
  model_name?: string | null;
}

export interface ChatResponsePayload {
  session_id: string;
  response: string;
  metrics: Record<string, unknown>;
}

export async function sendChat(
  payload: ChatRequestPayload
): Promise<ChatResponsePayload> {
  return apiClient.post<ChatResponsePayload>("/chat", payload);
}

