import { useChat } from "../../context/ChatContext";

export default function ChatWindow() {
  const { currentSession } = useChat();

  if (!currentSession) {
    return (
      <div
        style={{
          flex: 1,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          color: "#9ca3af",
          fontSize: 14,
        }}
      >
        暂无会话，请新建一个行程对话。
      </div>
    );
  }

  return (
    <div
      style={{
        flex: 1,
        display: "flex",
        flexDirection: "column",
        padding: 12,
        gap: 8,
      }}
    >
      <div
        className="card"
        style={{
          flex: 1,
          display: "flex",
          flexDirection: "column",
          padding: 16,
          overflow: "hidden",
        }}
      >
        <div
          style={{
            marginBottom: 8,
            fontSize: 13,
            color: "#6b7280",
          }}
        >
          {currentSession.city || "城市未设置"} ·{" "}
          {currentSession.dateRange || "日期未设置"}
        </div>
        <div
          style={{
            flex: 1,
            overflowY: "auto",
            paddingRight: 8,
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          {currentSession.messages.length === 0 && (
            <div
              style={{
                marginTop: 32,
                fontSize: 13,
                color: "#9ca3af",
                textAlign: "center",
              }}
            >
              还没有消息，先告诉助手你想去的城市和日期吧。
            </div>
          )}
          {currentSession.messages.map((msg) => {
            const isUser = msg.role === "user";
            return (
              <div
                key={msg.id}
                style={{
                  display: "flex",
                  justifyContent: isUser ? "flex-end" : "flex-start",
                }}
              >
                <div
                  style={{
                    maxWidth: "70%",
                    padding: "8px 12px",
                    borderRadius: 12,
                    fontSize: 14,
                    lineHeight: 1.6,
                    background: isUser ? "#1d8fce" : "#f3f4f6",
                    color: isUser ? "#f9fafb" : "#111827",
                    whiteSpace: "pre-wrap",
                  }}
                >
                  {msg.content}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

