export const API_URL = "http://127.0.0.1:8000";

// One wrapper for every request: sends JSON, and turns API errors into readable messages
async function request(path, options = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const detail = data?.detail;
    // FastAPI sends a string for our errors, and a list for validation errors (422)
        const error = new Error(typeof detail === "string" ? detail : "Please check your input and try again.");
        error.status = response.status;
        throw error;
  }
  return data;
}

export const listRepositories = () => request("/repositories");

export const addRepository = (url) =>
  request("/repositories", { method: "POST", body: JSON.stringify({ url }) });

export const getOverview = (repoId, refresh = false) =>
  request(`/repositories/${repoId}/overview${refresh ? "?refresh=true" : ""}`);


export const askQuestion = (repoId, question) =>
  request(`/repositories/${repoId}/ask`, { method: "POST", body: JSON.stringify({ question }) });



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