import { api } from "./api";

export const authApi = {
  login: (email, password) => api.post("/auth/login", { email, password }),
  logout: () => api.post("/auth/logout"),
  me: () => api.get("/auth/me"),
  changePassword: (current_password, new_password) => api.post("/auth/change-password", { current_password, new_password }),
};

export const systemApi = {
  status: () => api.get("/status"),
};

export const jobsApi = {
  stats: () => api.get("/jobs/stats"),
  list: (params) => api.get("/jobs", params),
  get: (id) => api.get(`/jobs/${id}`),
  update: (id, body) => api.patch(`/jobs/${id}`, body),
  remove: (id) => api.delete(`/jobs/${id}`),
  create: (files, { language, autoProcess = true } = {}) => {
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    if (language) form.append("language", language);
    form.append("auto_process", String(autoProcess));
    return api.upload("/jobs", form);
  },
  media: (id) => api.get(`/jobs/${id}/media`),
  addImage: (id, file) => {
    const form = new FormData();
    form.append("file", file);
    return api.upload(`/jobs/${id}/media`, form);
  },
  process: (id, target) => api.post(`/jobs/${id}/process${target ? `?target=${target}` : ""}`),
  retry: (id) => api.post(`/jobs/${id}/retry`),
  cancel: (id) => api.post(`/jobs/${id}/cancel`),
  publish: (id, platforms, overrides = {}) => api.post(`/jobs/${id}/publish`, { platforms, overrides, confirm: true }),
  logs: (id) => api.get(`/jobs/${id}/logs`),
  saveCaption: (id, caption) => api.put(`/jobs/${id}/caption`, caption),
  regenerateCaption: (id, mode) => api.post(`/jobs/${id}/caption/regenerate`, { mode }),
  setMusic: (id, trackId) => api.put(`/jobs/${id}/music`, { track_id: trackId }),
  regenerateVideo: (id) => api.post(`/jobs/${id}/video/regenerate`),
};

export const mediaApi = {
  list: (params) => api.get("/media", params),
  remove: (id) => api.delete(`/media/${id}`),
  replace: (id, file) => {
    const form = new FormData();
    form.append("file", file);
    return api.upload(`/media/${id}/replace`, form);
  },
  regenerate: (id) => api.post(`/media/${id}/regenerate`),
};

export const aiApi = {
  status: () => api.get("/ai/status"),
  usage: (days = 30) => api.get("/ai/usage", { days }),
  generations: (params) => api.get("/ai/generations", params),
  prompts: (type) => api.get("/ai/prompts", { type }),
  promptTypes: () => api.get("/ai/prompts/types"),
  createPrompt: (body) => api.post("/ai/prompts", body),
  updatePrompt: (id, body) => api.put(`/ai/prompts/${id}`, body),
  duplicatePrompt: (id) => api.post(`/ai/prompts/${id}/duplicate`),
  activatePrompt: (id) => api.post(`/ai/prompts/${id}/activate`),
  deletePrompt: (id) => api.delete(`/ai/prompts/${id}`),
  testPrompt: (body) => api.post("/ai/prompts/test", body),
};

export const musicApi = {
  list: (params) => api.get("/music", params),
  moods: () => api.get("/music/moods"),
  upload: (file, meta) => {
    const form = new FormData();
    form.append("file", file);
    Object.entries(meta).forEach(([key, value]) => value && form.append(key, value));
    return api.upload("/music", form);
  },
  update: (id, body) => api.put(`/music/${id}`, body),
  remove: (id) => api.delete(`/music/${id}`),
  scan: () => api.post("/music/scan"),
  analyze: (id) => api.post(`/music/${id}/analyze`),
  analyzeAll: () => api.post("/music/analyze"),
};

export const socialApi = {
  overview: () => api.get("/social"),
  connect: (platform) => api.get(`/social/${platform}/connect`),
  disconnect: (platform) => api.delete(`/social/${platform}`),
  test: (service) => api.post(`/social/${service}/test`),
  activate: (accountId) => api.post(`/social/accounts/${accountId}/activate`),
};

export const telegramApi = {
  summary: () => api.get("/telegram/summary"),
  messages: (params) => api.get("/telegram/messages", params),
};

export const logsApi = {
  list: (params) => api.get("/logs", params),
  services: () => api.get("/logs/services"),
  publications: (params) => api.get("/logs/publications", params),
  publicationHistory: (params) => api.get("/logs/publication-history", params),
};

export const settingsApi = {
  get: () => api.get("/settings"),
  update: (changes) => api.put("/settings", changes),
};
