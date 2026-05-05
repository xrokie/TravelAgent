import TopNav from "../components/layout/TopNav";
import SessionSidebar from "../components/chat/SessionSidebar";
import ChatWindow from "../components/chat/ChatWindow";
import MessageInput from "../components/chat/MessageInput";
import ModelSelector from "../components/settings/ModelSelector";
import { useChat } from "../context/ChatContext";
import { getDependencyHealth, listToolStatus } from "../api/chat";
import { useEffect, useState } from "react";

export default function ChatPage() {
  const {
    createSession,
    currentSession,
    updateSessionMeta,
    toolTrace,
    memoryHits,
    memories,
  } = useChat();
  const [toolStatus, setToolStatus] = useState<Array<{ name: string; configured: boolean; status: string }>>([]);
  const [dependencySummary, setDependencySummary] = useState<string>("检查中");

  useEffect(() => {
    listToolStatus()
      .then((res) => setToolStatus(res.tools))
      .catch(() => setToolStatus([]));
    getDependencyHealth()
      .then((res) => {
        const keys = res.keys as Record<string, unknown> | undefined;
        setDependencySummary(
          keys
            ? `搜索 ${keys.search ? "可用" : "未配置"} · 地图 ${keys.amap ? "可用" : "未配置"} · 天气 ${keys.qweather ? "真实" : "Mock"}`
            : "已连接"
        );
      })
      .catch(() => setDependencySummary("依赖检查失败"));
  }, []);

  return (
    <div className="app-shell">
      <TopNav onNewSession={() => void createSession()} />
      <main className="app-main">
        <SessionSidebar
          onNewSession={() => void createSession()}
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
            width: 320,
            padding: 12,
            display: "flex",
            flexDirection: "column",
            gap: 12,
            overflowY: "auto",
          }}
        >
          <ModelSelector />
          <div className="card" style={{ padding: 12, fontSize: 13 }}>
            <div style={{ fontWeight: 600, marginBottom: 8 }}>依赖状态</div>
            <div style={{ color: "#4b5563", marginBottom: 8 }}>{dependencySummary}</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {toolStatus.map((tool) => (
                <div key={tool.name} style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span style={{ color: "#111827" }}>{tool.name}</span>
                  <span style={{ color: tool.configured ? "#047857" : "#b45309" }}>{tool.status}</span>
                </div>
              ))}
            </div>
          </div>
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
          <div className="card" style={{ padding: 12, fontSize: 13 }}>
            <div style={{ fontWeight: 600, marginBottom: 8 }}>工具轨迹</div>
            {toolTrace.length === 0 ? (
              <div style={{ color: "#9ca3af" }}>暂无工具调用</div>
            ) : (
              toolTrace.map((tool) => (
                <div key={tool.id} style={{ borderTop: "1px solid #eef2f7", paddingTop: 8, marginTop: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                    <strong>{tool.name}</strong>
                    <span style={{ color: tool.status === "success" ? "#047857" : "#b91c1c" }}>{tool.status}</span>
                  </div>
                  <div style={{ color: "#6b7280", marginTop: 4 }}>{Math.round(tool.latency_ms)} ms · round {tool.round}</div>
                  <div style={{ color: "#374151", marginTop: 4, lineHeight: 1.5 }}>{tool.result_preview}</div>
                </div>
              ))
            )}
          </div>
          <div className="card" style={{ padding: 12, fontSize: 13 }}>
            <div style={{ fontWeight: 600, marginBottom: 8 }}>记忆</div>
            {memoryHits.length > 0 && (
              <div style={{ marginBottom: 10 }}>
                <div style={{ color: "#6b7280", marginBottom: 4 }}>本轮命中</div>
                {memoryHits.map((memory) => (
                  <div key={memory.id} style={{ color: "#374151", marginBottom: 4 }}>
                    [{memory.category}] {memory.content}
                  </div>
                ))}
              </div>
            )}
            {memories.length === 0 ? (
              <div style={{ color: "#9ca3af" }}>暂无长期记忆</div>
            ) : (
              memories.slice(0, 8).map((memory) => (
                <div key={`${memory.id}-${memory.content}`} style={{ borderTop: "1px solid #eef2f7", paddingTop: 6, marginTop: 6 }}>
                  <span style={{ color: "#0f766e" }}>[{memory.category}]</span> {memory.content}
                </div>
              ))
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
