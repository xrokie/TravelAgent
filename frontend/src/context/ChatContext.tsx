import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import {
  BackendMessage,
  BackendSession,
  MemoryHit,
  ToolTraceItem,
  createBackendSession,
  deleteBackendSession,
  listMemories,
  listMessages,
  listSessions,
} from "../api/chat";
import { useAuth } from "./AuthContext";

export type Role = "user" | "assistant";

export interface Message {
  id: string;
  role: Role;
  content: string;
  timestamp: string;
}

export interface Session {
  id: string;
  title: string;
  city?: string;
  dateRange?: string;
  modelId: string;
  createdAt: string;
  updatedAt: string;
  messages: Message[];
  messageCount?: number;
}

interface ChatContextValue {
  sessions: Session[];
  currentSessionId: string | null;
  currentSession: Session | null;
  loadingSessions: boolean;
  toolTrace: ToolTraceItem[];
  memoryHits: MemoryHit[];
  memories: Array<MemoryHit & { session_id?: string | null }>;
  setCurrentSessionId: (id: string) => void;
  createSession: (payload?: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>) => Promise<Session>;
  removeSession: (id: string) => Promise<void>;
  appendMessage: (sessionId: string, message: Message) => void;
  updateSessionMeta: (id: string, meta: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>) => void;
  refreshSessions: () => Promise<void>;
  refreshMessages: (sessionId: string) => Promise<void>;
  refreshMemories: () => Promise<void>;
  setToolTrace: (items: ToolTraceItem[]) => void;
  setMemoryHits: (items: MemoryHit[]) => void;
}

const ChatContext = createContext<ChatContextValue | undefined>(undefined);

function toIso(seconds?: number) {
  return new Date((seconds || Date.now() / 1000) * 1000).toISOString();
}

function fromBackendSession(session: BackendSession): Session {
  return {
    id: session.id,
    title: session.title || "新的行程对话",
    city: session.city || undefined,
    dateRange: session.date_range || undefined,
    modelId: session.model_id || "qwen3-0_6b_lora_v2_merged",
    createdAt: toIso(session.created_at),
    updatedAt: toIso(session.updated_at),
    messages: [],
    messageCount: session.message_count,
  };
}

function fromBackendMessage(message: BackendMessage): Message {
  return {
    id: message.id,
    role: message.role,
    content: message.content,
    timestamp: toIso(message.created_at),
  };
}

export const ChatProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const userId = user?.id ?? "guest";
  const [sessions, setSessions] = useState<Session[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [loadingSessions, setLoadingSessions] = useState(false);
  const [toolTrace, setToolTrace] = useState<ToolTraceItem[]>([]);
  const [memoryHits, setMemoryHits] = useState<MemoryHit[]>([]);
  const [memories, setMemories] = useState<Array<MemoryHit & { session_id?: string | null }>>([]);

  const currentSession = useMemo(
    () => sessions.find((s) => s.id === currentSessionId) || null,
    [sessions, currentSessionId]
  );

  const refreshSessions = async () => {
    setLoadingSessions(true);
    try {
      const res = await listSessions(userId);
      const next = res.sessions.map(fromBackendSession);
      setSessions((prev) =>
        next.map((session) => ({
          ...session,
          messages: prev.find((item) => item.id === session.id)?.messages || [],
        }))
      );
      setCurrentSessionId((prev) => prev || next[0]?.id || null);
    } finally {
      setLoadingSessions(false);
    }
  };

  const refreshMessages = async (sessionId: string) => {
    const res = await listMessages(userId, sessionId);
    const messages = res.messages.map(fromBackendMessage);
    setSessions((prev) => prev.map((s) => (s.id === sessionId ? { ...s, messages } : s)));
  };

  const refreshMemories = async () => {
    const res = await listMemories(userId, currentSessionId || undefined);
    setMemories(res.memories);
  };

  useEffect(() => {
    refreshSessions().catch(() => {
      setSessions([]);
      setCurrentSessionId(null);
    });
  }, [userId]);

  useEffect(() => {
    if (currentSessionId) {
      refreshMessages(currentSessionId).catch(() => undefined);
      refreshMemories().catch(() => undefined);
    }
  }, [currentSessionId, userId]);

  const createSession = async (
    payload?: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>
  ): Promise<Session> => {
    const res = await createBackendSession({
      user_id: userId,
      title: payload?.title || "新的行程对话",
      city: payload?.city,
      date_range: payload?.dateRange,
      model_id: payload?.modelId || "qwen3-0_6b_lora_v2_merged",
    });
    const now = new Date().toISOString();
    const session: Session = {
      id: res.session_id,
      title: payload?.title || "新的行程对话",
      city: payload?.city,
      dateRange: payload?.dateRange,
      modelId: payload?.modelId || "qwen3-0_6b_lora_v2_merged",
      createdAt: now,
      updatedAt: now,
      messages: [],
    };
    setSessions((prev) => [session, ...prev]);
    setCurrentSessionId(session.id);
    return session;
  };

  const removeSession = async (id: string) => {
    await deleteBackendSession(userId, id);
    setSessions((prev) => prev.filter((s) => s.id !== id));
    setCurrentSessionId((prevId) => {
      if (prevId === id) {
        const remaining = sessions.filter((s) => s.id !== id);
        return remaining[0]?.id ?? null;
      }
      return prevId;
    });
  };

  const appendMessage = (sessionId: string, message: Message) => {
    setSessions((prev) =>
      prev.map((s) =>
        s.id === sessionId
          ? { ...s, messages: [...s.messages, message], updatedAt: message.timestamp }
          : s
      )
    );
  };

  const updateSessionMeta = (
    id: string,
    meta: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>
  ) => {
    setSessions((prev) =>
      prev.map((s) => (s.id === id ? { ...s, ...meta, updatedAt: new Date().toISOString() } : s))
    );
  };

  const value: ChatContextValue = {
    sessions,
    currentSessionId,
    currentSession,
    loadingSessions,
    toolTrace,
    memoryHits,
    memories,
    setCurrentSessionId,
    createSession,
    removeSession,
    appendMessage,
    updateSessionMeta,
    refreshSessions,
    refreshMessages,
    refreshMemories,
    setToolTrace,
    setMemoryHits,
  };

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
};

export const useChat = (): ChatContextValue => {
  const ctx = useContext(ChatContext);
  if (!ctx) throw new Error("useChat must be used within ChatProvider");
  return ctx;
};
