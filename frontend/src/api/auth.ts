import { apiClient } from "./client";
import type { User } from "../context/AuthContext";

interface AuthResponse {
  token: string;
  user: User;
}

export async function loginApi(payload: {
  email: string;
  password: string;
}): Promise<AuthResponse> {
  // 后端尚未实现时，可以先改为 /health 做联通测试
  return apiClient.post<AuthResponse>("/auth/login", payload);
}

export async function registerApi(payload: {
  username: string;
  email: string;
  password: string;
}): Promise<AuthResponse> {
  return apiClient.post<AuthResponse>("/auth/register", payload);
}

