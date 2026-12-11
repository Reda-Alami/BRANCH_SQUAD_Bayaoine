const BASE_URL = "http://127.0.0.1:8000";

async function request(path, options = {}) {
  const response = await fetch(`${BASE_URL}${path}`, options);

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      typeof error.detail === "string"
        ? error.detail
        : `API error: ${response.status}`
    );
  }

  return response.json();
}

export const api = {

  policies: () => request("/api/policies"),

  createClaim: (data) =>
    request("/api/claims", {
      method: "POST",
      body: data,
    }),


  form: (file, isSynthetic = false) => {
    const data = new FormData();

    data.append("file", file);
    data.append("is_synthetic", String(isSynthetic));

    return request("/api/forms/analyze", {
      method: "POST",
      body: data,
    });
  },

  health: () => request("/api/health"),

  dashboard: () => request("/api/dashboard"),

  claims: () => request("/api/claims"),

  claim: (id) => request(`/api/claims/${id}`),

  analyze: (id) =>
    request(`/api/claims/${id}/analyze`, {
      method: "POST",
    }),

  analyzeAll: () =>
    request("/api/analyze-all", {
      method: "POST",
    }),

  graph: (id) => request(`/api/claims/${id}/graph`),

  vision: (file) => {
    const data = new FormData();
    data.append("file", file);

    return request("/api/vision/analyze", {
      method: "POST",
      body: data,
    });
  },

  document: (file, claimId, policyId) => {
    const data = new FormData();

    data.append("file", file);
    data.append("claim_id", claimId);
    data.append("policy_id", policyId);

    return request("/api/documents/analyze", {
      method: "POST",
      body: data,
    });
  },
};
