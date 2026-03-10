import { Link, useNavigate } from "react-router-dom";
import { FormEvent, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { loginApi } from "../api/auth";

export default function LoginPage() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email || !password) {
      setError("请输入邮箱和密码");
      return;
    }
    setLoading(true);
    try {
      const res = await loginApi({ email, password });
      login(res);
      navigate("/chat", { replace: true });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "登录失败，请稍后再试"
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "24px",
        background:
          "radial-gradient(circle at top left, #2bb4a0 0, transparent 50%), #f5f5f7",
      }}
    >
      <div
        className="card"
        style={{
          display: "flex",
          maxWidth: 880,
          width: "100%",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            flex: 1,
            padding: "32px",
            background:
              "radial-gradient(circle at top left, #2bb4a0 0, #1d8fce 60%)",
            color: "#fff",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <div>
            <h1 style={{ fontSize: 28, marginBottom: 16 }}>Travel Assistant</h1>
            <p style={{ opacity: 0.9, lineHeight: 1.6 }}>
              为你的每一次出行，生成量身定制的行程方案。支持城市、日期范围和偏好设置，帮你快速决策吃住行玩。
            </p>
          </div>
          <div style={{ fontSize: 12, opacity: 0.8 }}>
            本界面仅为内部调试使用，可后续扩展为正式上线版本。
          </div>
        </div>

        <div
          style={{
            flex: 1,
            padding: "32px",
            display: "flex",
            flexDirection: "column",
            gap: 16,
          }}
        >
          <h2 style={{ fontSize: 22, margin: 0 }}>登录账号</h2>
          <p style={{ fontSize: 13, color: "#6b7280", margin: 0 }}>
            使用你的账号登录以保存会话和偏好设置。
          </p>

          <form
            onSubmit={handleSubmit}
            style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 12 }}
          >
            <label style={{ fontSize: 14 }}>
              邮箱
              <input
                className="input"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                style={{ marginTop: 4 }}
              />
            </label>
            <label style={{ fontSize: 14 }}>
              密码
              <input
                className="input"
                type="password"
                placeholder="至少 8 位密码"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                style={{ marginTop: 4 }}
              />
            </label>

            {error && (
              <div
                style={{
                  fontSize: 13,
                  color: "#b91c1c",
                  background: "#fee2e2",
                  borderRadius: 6,
                  padding: "8px 10px",
                }}
              >
                {error}
              </div>
            )}

            <button
              className="btn-primary"
              type="submit"
              disabled={loading}
              style={{ marginTop: 8 }}
            >
              {loading ? "登录中..." : "登录"}
            </button>
          </form>

          <div style={{ fontSize: 13, color: "#6b7280", marginTop: "auto" }}>
            还没有账号？{" "}
            <Link to="/register" style={{ color: "#1d8fce", fontWeight: 500 }}>
              立即注册
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

