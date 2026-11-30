const API_BASE = "/api";

async function req(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || "Request failed");
  }
  return data;
}

export const api = {
  listSessions: () => req("/sessions"),
  createSession: (customer_name = "Walk-in / Cash", title = null) =>
    req("/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ customer_name, title }),
    }),
  getSession: (id) => req(`/sessions/${id}`),
  updateSession: (id, payload) =>
    req(`/sessions/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteSession: (id) => req(`/sessions/${id}`, { method: "DELETE" }),
  addEntry: (sessionId, payload = {}) =>
    req(`/sessions/${sessionId}/entries`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateEntry: (sessionId, entryId, payload) =>
    req(`/sessions/${sessionId}/entries/${entryId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteEntry: (sessionId, entryId) =>
    req(`/sessions/${sessionId}/entries/${entryId}`, { method: "DELETE" }),
  uploadVoice: (sessionId, wavBlob, language) => {
    const form = new FormData();
    form.append("audio", wavBlob, "voice.wav");
    form.append("language", language);
    return req(`/sessions/${sessionId}/voice`, { method: "POST", body: form });
  },
  paperUrl: (sessionId) => `${API_BASE}/sessions/${sessionId}/paper`,
};
