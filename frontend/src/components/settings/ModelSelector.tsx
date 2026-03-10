import { STATIC_MODELS } from "../../api/models";
import { useChat } from "../../context/ChatContext";

export default function ModelSelector() {
  const { currentSession, updateSessionMeta } = useChat();

  if (!currentSession) return null;

  return (
    <div
      className="card"
      style={{
        padding: 12,
        marginBottom: 12,
        display: "flex",
        flexDirection: "column",
        gap: 6,
      }}
    >
      <div style={{ fontSize: 13, fontWeight: 500 }}>模型选择</div>
      <select
        className="input"
        value={currentSession.modelId}
        onChange={(e) =>
          updateSessionMeta(currentSession.id, { modelId: e.target.value })
        }
        style={{ marginTop: 4, fontSize: 13 }}
      >
        {STATIC_MODELS.map((m) => (
          <option key={m.id} value={m.id}>
            {m.name}
          </option>
        ))}
      </select>
      <div style={{ fontSize: 11, color: "#6b7280" }}>
        当前仅接入本地微调模型，后续可在此扩展更多模型选项。
      </div>
    </div>
  );
}

