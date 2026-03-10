import { useChat } from "../../context/ChatContext";
import type { Session } from "../../context/ChatContext";

interface SessionSidebarProps {
  onNewSession: () => void;
  onEditSessionMeta: (session: Session) => void;
}

export default function SessionSidebar({
  onNewSession,
  onEditSessionMeta,
}: SessionSidebarProps) {
  const { sessions, currentSessionId, setCurrentSessionId, removeSession } =
    useChat();

  return (
    <aside
      style={{
        width: 260,
        borderRight: "1px solid #e5e7eb",
        padding: 12,
        display: "flex",
        flexDirection: "column",
        gap: 8,
        background: "#f9fafb",
      }}
    >
      <button
        className="btn-primary"
        type="button"
        onClick={onNewSession}
        style={{ width: "100%", fontSize: 13, height: 34 }}
      >
        新建行程对话
      </button>

      <div
        style={{
          fontSize: 12,
          color: "#6b7280",
          marginTop: 4,
          marginBottom: 4,
        }}
      >
        会话
      </div>

      <div
        style={{
          flex: 1,
          overflowY: "auto",
          display: "flex",
          flexDirection: "column",
          gap: 4,
        }}
      >
        {sessions.map((session) => {
          const isActive = session.id === currentSessionId;
          return (
            <button
              key={session.id}
              type="button"
              onClick={() => setCurrentSessionId(session.id)}
              onDoubleClick={() => onEditSessionMeta(session)}
              style={{
                textAlign: "left",
                padding: "8px 10px",
                borderRadius: 8,
                border: "none",
                cursor: "pointer",
                background: isActive ? "#e0f2fe" : "transparent",
                display: "flex",
                flexDirection: "column",
                gap: 4,
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 6,
                }}
              >
                <span
                  style={{
                    fontSize: 13,
                    fontWeight: isActive ? 600 : 500,
                    color: "#111827",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {session.title || "未命名行程"}
                </span>
                <span
                  style={{
                    fontSize: 10,
                    padding: "2px 6px",
                    borderRadius: 999,
                    background: "#e5f9f5",
                    color: "#0f766e",
                  }}
                >
                  {session.modelId === "qwen3-0_6b_lora_v2_merged"
                    ? "Qwen3-0.6B"
                    : session.modelId}
                </span>
              </div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 4,
                }}
              >
                <span
                  style={{
                    fontSize: 11,
                    color: "#6b7280",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {session.city || "城市未设置"} ·{" "}
                  {session.dateRange || "日期未设置"}
                </span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    if (
                      window.confirm(
                        `确定要删除会话「${session.title || "未命名行程"}」吗？`
                      )
                    ) {
                      removeSession(session.id);
                    }
                  }}
                  style={{
                    background: "transparent",
                    border: "none",
                    fontSize: 11,
                    color: "#9ca3af",
                    cursor: "pointer",
                  }}
                >
                  ×
                </button>
              </div>
            </button>
          );
        })}
      </div>
    </aside>
  );
}

