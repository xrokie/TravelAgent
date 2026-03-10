import { Link, useNavigate } from "react-router-dom";
import { FormEvent, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { registerApi } from "../api/auth";

export default function RegisterPage() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!username || !email || !password) {
      setError("请完整填写所有字段");
      return;
    }
    if (password.length < 8) {
      setError("密码长度至少 8 位");
      return;
    }
    if (password !== confirmPassword) {
      setError("两次输入的密码不一致");
      return;
    }
    setLoading(true);
    try {
      const res = await registerApi({ username, email, password });
      login(res);
      navigate("/chat", { replace: true });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "注册失败，请稍后再试"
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
          maxWidth: 520,
          width: "100%",
          padding: "32px",
          display: "flex",
          flexDirection: "column",
          gap: 16,
        }}
      >
        <h2 style={{ fontSize: 22, margin: 0 }}>创建新账号</h2>
        <p style={{ fontSize: 13, color: "#6b7280", margin: 0 }}>
          注册后可以保存你的会话历史，为后续记忆和个性化推荐打基础。
        </p>

        <form
          onSubmit={handleSubmit}
          style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 12 }}
        >
          <label style={{ fontSize: 14 }}>
            昵称
            <input
              className="input"
              placeholder="例如：张三"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              style={{ marginTop: 4 }}
            />
          </label>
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
          <label style={{ fontSize: 14 }}>
            确认密码
            <input
              className="input"
              type="password"
              placeholder="再次输入密码"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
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
            {loading ? "注册中..." : "注册并登录"}
          </button>
        </form>

        <div style={{ fontSize: 13, color: "#6b7280", marginTop: "auto" }}>
          已有账号？{" "}
          <Link to="/login" style={{ color: "#1d8fce", fontWeight: 500 }}>
            返回登录
          </Link>
        </div>
      </div>
    </div>
  );
}

