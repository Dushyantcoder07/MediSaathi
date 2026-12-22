import { apiRequest } from "./client.js";

export const listProfiles = () => apiRequest("/profiles");
export const getProfile = (id) => apiRequest(`/profiles/${id}`);
export const createProfile = (data) => apiRequest("/profiles", { method: "POST", body: data });
export const updateProfile = (id, data) =>
  apiRequest(`/profiles/${id}`, { method: "PUT", body: data });
export const deleteProfile = (id) => apiRequest(`/profiles/${id}`, { method: "DELETE" });
export const recordConsent = (id, kind) =>
  apiRequest(`/profiles/${id}/consents`, { method: "POST", body: { kind } });