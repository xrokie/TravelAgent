import TopNav from "../components/layout/TopNav";
import SessionSidebar from "../components/chat/SessionSidebar";
import ChatWindow from "../components/chat/ChatWindow";
import MessageInput from "../components/chat/MessageInput";
import ModelSelector from "../components/settings/ModelSelector";
import { useChat } from "../context/ChatContext";

export default function ChatPage() {
  const { createSession, currentSession, updateSessionMeta } = useChat();

  return (
    <div className="app-shell">
      <TopNav onNewSession={() => createSession()} />
      <main className="app-main">
        <SessionSidebar
          onNewSession={() => createSession()}
          onEditSessionMeta={(session) => {
            const title = window.prompt("会话标题", session.title);
            if (title && title !== session.title) {
              updateSessionMeta(session.id, { title });
            }
          }}
        />
        <section
          style={{
            flex: 1,
            display: "flex",
            flexDirection: "column",
            borderRight: "1px solid #e5e7eb",
            background: "#f3f4f6",
          }}
        >
          <ChatWindow />
          <MessageInput />
        </section>
        <aside
          style={{
            width: 260,
            padding: 12,
            display: "flex",
            flexDirection: "column",
            gap: 12,
          }}
        >
          <ModelSelector />
          <div className="card" style={{ padding: 12, fontSize: 13 }}>
            <div style={{ fontWeight: 500, marginBottom: 6 }}>会话信息</div>
            {currentSession ? (
              <>
                <div style={{ marginBottom: 4 }}>
                  <span style={{ color: "#6b7280" }}>标题：</span>
                  {currentSession.title || "未命名行程"}
                </div>
                <div style={{ marginBottom: 4 }}>
                  <span style={{ color: "#6b7280" }}>城市：</span>
                  {currentSession.city || "未设置"}
                </div>
                <div style={{ marginBottom: 4 }}>
                  <span style={{ color: "#6b7280" }}>日期：</span>
                  {currentSession.dateRange || "未设置"}
                </div>
                <button
                  type="button"
                  className="btn-primary"
                  style={{ marginTop: 8, width: "100%", fontSize: 13 }}
                  onClick={() => {
                    const city = window.prompt(
                      "出行城市（例如：杭州）",
                      currentSession.city || ""
                    );
                    const dateRange = window.prompt(
                      "出行日期范围（例如：2025-09-15~2025-09-20）",
                      currentSession.dateRange || ""
                    );
                    updateSessionMeta(currentSession.id, {
                      city: city || undefined,
                      dateRange: dateRange || undefined,
                    });
                  }}
                >
                  编辑城市和日期
                </button>
              </>
            ) : (
              <div style={{ color: "#9ca3af" }}>暂无选中的会话。</div>
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}

