import { FormEvent, useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { useChat } from "../../context/ChatContext";
import { sendChat } from "../../api/chat";

export default function MessageInput() {
  const { user } = useAuth();
  const { currentSession, appendMessage, setToolTrace, setMemoryHits, refreshMemories } = useChat();
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  if (!currentSession) {
    return null;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const content = input.trim();
    if (!content) return;
    const now = new Date().toISOString();
    const userMessage = {
      id: crypto.randomUUID(),
      role: "user" as const,
      content,
      timestamp: now,
    };
    appendMessage(currentSession.id, userMessage);
    setInput("");
    setLoading(true);
    try {
      const res = await sendChat({
        session_id: currentSession.id,
        user_id: user?.id ?? "guest",
        user_input: content,
        user_name: user?.name ?? "用户",
        user_city_id: "101010100",
        travel_date_range: currentSession.dateRange ?? "2025-09-15~2025-10-05",
        start_coordinates: "116.481028,39.989643",
        city: currentSession.city,
        model_name: currentSession.modelId,
      });
      setToolTrace(res.tool_trace || []);
      setMemoryHits(res.memory_hits || []);
      const assistantMessage = {
        id: crypto.randomUUID(),
        role: "assistant" as const,
        content: res.response,
        timestamp: new Date().toISOString(),
      };
      appendMessage(currentSession.id, assistantMessage);
      refreshMemories().catch(() => undefined);
    } catch (err) {
      const assistantMessage = {
        id: crypto.randomUUID(),
        role: "assistant" as const,
        content:
          err instanceof Error
            ? `请求失败：${err.message}`
            : "请求失败，请稍后再试。",
        timestamp: new Date().toISOString(),
      };
      appendMessage(currentSession.id, assistantMessage);
    } finally {
      setLoading(false);
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      style={{
        borderTop: "1px solid #e5e7eb",
        padding: 12,
        display: "flex",
        gap: 8,
        alignItems: "flex-end",
        background: "#ffffff",
      }}
    >
      <textarea
        className="input"
        rows={2}
        placeholder="输入你想去的目的地、预算或出行偏好..."
        value={input}
        onChange={(e) => setInput(e.target.value)}
        style={{ resize: "none" }}
      />
      <button
        className="btn-primary"
        type="submit"
        disabled={loading}
        style={{ height: 40, paddingInline: 16 }}
      >
        {loading ? "生成中..." : "发送"}
      </button>
    </form>
  );
}
