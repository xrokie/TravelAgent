import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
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
}

interface ChatContextValue {
  sessions: Session[];
  currentSessionId: string | null;
  currentSession: Session | null;
  setCurrentSessionId: (id: string) => void;
  createSession: (payload?: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>) => Session;
  removeSession: (id: string) => void;
  appendMessage: (sessionId: string, message: Message) => void;
  updateSessionMeta: (id: string, meta: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>) => void;
}

const ChatContext = createContext<ChatContextValue | undefined>(undefined);

const STORAGE_KEY_PREFIX = "travel_assistant_sessions_";

function makeStorageKey(userId: string | null | undefined) {
  return `${STORAGE_KEY_PREFIX}${userId ?? "guest"}`;
}

export const ChatProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const { user } = useAuth();
  const storageKey = useMemo(() => makeStorageKey(user?.id), [user?.id]);

  const [sessions, setSessions] = useState<Session[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);

  useEffect(() => {
    const raw = window.localStorage.getItem(storageKey);
    if (raw) {
      try {
        const parsed = JSON.parse(raw) as {
          sessions: Session[];
          currentSessionId: string | null;
        };
        setSessions(parsed.sessions);
        setCurrentSessionId(parsed.currentSessionId);
        return;
      } catch {
        window.localStorage.removeItem(storageKey);
      }
    }
    const now = new Date().toISOString();
    const initial: Session = {
      id: crypto.randomUUID(),
      title: "新的行程对话",
      modelId: "qwen3-0_6b_lora_v2_merged",
      createdAt: now,
      updatedAt: now,
      messages: [],
    };
    setSessions([initial]);
    setCurrentSessionId(initial.id);
  }, [storageKey]);

  useEffect(() => {
    const payload = JSON.stringify({ sessions, currentSessionId });
    window.localStorage.setItem(storageKey, payload);
  }, [sessions, currentSessionId, storageKey]);

  const createSession = (
    payload?: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>
  ): Session => {
    const now = new Date().toISOString();
    const session: Session = {
      id: crypto.randomUUID(),
      title: payload?.title || "新的行程对话",
      city: payload?.city,
      dateRange: payload?.dateRange,
      modelId: payload?.modelId || "qwen3-0_6b_lora_v2_merged",
      createdAt: now,
      updatedAt: now,
      messages: [],
    };
    setSessions((prev) => [...prev, session]);
    setCurrentSessionId(session.id);
    return session;
  };

  const removeSession = (id: string) => {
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
          ? {
              ...s,
              messages: [...s.messages, message],
              updatedAt: message.timestamp,
            }
          : s
      )
    );
  };

  const updateSessionMeta = (
    id: string,
    meta: Partial<Pick<Session, "title" | "city" | "dateRange" | "modelId">>
  ) => {
    setSessions((prev) =>
      prev.map((s) =>
        s.id === id
          ? {
              ...s,
              ...meta,
              updatedAt: new Date().toISOString(),
            }
          : s
      )
    );
  };

  const value: ChatContextValue = {
    sessions,
    currentSessionId,
    currentSession: sessions.find((s) => s.id === currentSessionId) || null,
    setCurrentSessionId,
    createSession,
    removeSession,
    appendMessage,
    updateSessionMeta,
  };

  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
};

export const useChat = (): ChatContextValue => {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error("useChat must be used within ChatProvider");
  }
  return ctx;
};

