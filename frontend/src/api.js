export const API_URL = "http://127.0.0.1:8000";

// ---------- Token storage ----------
const TOKEN_KEY = "codesage_token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (token) => localStorage.setItem(TOKEN_KEY, token);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

// App.jsx registers a function here that signs the user out when the server rejects the token
let onUnauthorized = null;
export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler;
}

// One wrapper for every request: sends JSON, attaches the token, turns API errors into readable messages
async function request(path, options = {}) {
  const token = getToken();
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  const data = await response.json().catch(() => null);

  if (!response.ok) {
    // An expired or invalid token on a normal request means: sign the user out
    if (response.status === 401 && token && !path.startsWith("/auth/")) {
      clearToken();
      onUnauthorized?.();
    }
    const detail = data?.detail;
    const error = new Error(typeof detail === "string" ? detail : "Please check your input and try again.");
    error.status = response.status;
    throw error;
  }
  return data;
}

// ---------- Accounts ----------
export const register = (email, password) =>
  request("/auth/register", { method: "POST", body: JSON.stringify({ email, password }) });

export const login = (email, password) =>
  request("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });

export const getMe = () => request("/auth/me");

// ---------- Repositories ----------
export const listRepositories = () => request("/repositories");

export const addRepository = (url) =>
  request("/repositories", { method: "POST", body: JSON.stringify({ url }) });

export const getOverview = (repoId, refresh = false) =>
  request(`/repositories/${repoId}/overview${refresh ? "?refresh=true" : ""}`);

export const askQuestion = (repoId, question) =>
  request(`/repositories/${repoId}/ask`, { method: "POST", body: JSON.stringify({ question }) });

// ---------- Onboarding ----------
export const getOnboarding = (repoId) => request(`/repositories/${repoId}/onboarding`);

export const createOnboarding = (repoId, level, familiarWith) =>
  request(`/repositories/${repoId}/onboarding`, {
    method: "POST",
    body: JSON.stringify({ level, familiar_with: familiarWith }),
  });

export const setStepCompleted = (repoId, stepId, completed) =>
  request(`/repositories/${repoId}/onboarding/steps/${stepId}`, {
    method: "PUT",
    body: JSON.stringify({ completed }),
  });

export const getLesson = (repoId, stepId) =>
  request(`/repositories/${repoId}/onboarding/steps/${stepId}/lesson`, { method: "POST" });