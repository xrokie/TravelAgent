import { useAuth } from "../../context/AuthContext";

interface TopNavProps {
  onNewSession: () => void;
}

export default function TopNav({ onNewSession }: TopNavProps) {
  const { user, logout } = useAuth();

  return (
    <header
      style={{
        height: 56,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "0 20px",
        borderBottom: "1px solid #e5e7eb",
        background: "#ffffffbf",
        backdropFilter: "blur(16px)",
        position: "sticky",
        top: 0,
        zIndex: 10,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <div
          style={{
            width: 26,
            height: 26,
            borderRadius: 8,
            background:
              "conic-gradient(from 180deg at 50% 50%, #2bb4a0, #1d8fce, #2bb4a0)",
          }}
        />
        <div>
          <div style={{ fontWeight: 600, fontSize: 16 }}>Travel Assistant</div>
          <div style={{ fontSize: 11, color: "#6b7280" }}>
            旅行行程规划 · 酒店路线辅助
          </div>
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <button
          className="btn-primary"
          type="button"
          onClick={onNewSession}
          style={{ paddingInline: 12, height: 34, fontSize: 13 }}
        >
          新建行程对话
        </button>
        {user && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              fontSize: 13,
            }}
          >
            <div
              style={{
                width: 30,
                height: 30,
                borderRadius: "999px",
                background:
                  "linear-gradient(135deg, #2bb4a0 0, #1d8fce 50%, #6366f1 100%)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#fff",
                fontSize: 13,
                fontWeight: 600,
              }}
            >
              {user.name.charAt(0)}
            </div>
            <div style={{ display: "flex", flexDirection: "column" }}>
              <span style={{ fontWeight: 500 }}>{user.name}</span>
              <span style={{ fontSize: 11, color: "#6b7280" }}>
                {user.email}
              </span>
            </div>
            <button
              type="button"
              onClick={logout}
              style={{
                border: "none",
                background: "transparent",
                fontSize: 12,
                color: "#6b7280",
                cursor: "pointer",
              }}
            >
              退出
            </button>
          </div>
        )}
      </div>
    </header>
  );
}

