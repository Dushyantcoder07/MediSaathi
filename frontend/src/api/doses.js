import { apiRequest } from "./client.js";

export const syncDoses = (profileId) =>
  apiRequest(`/profiles/${profileId}/doses/sync`, { method: "POST" });
export const getDueDoses = (profileId) => apiRequest(`/profiles/${profileId}/doses/due`);
export const getDoseHistory = (profileId, params = {}) => {
  const search = new URLSearchParams();
  if (params.from) search.set("from", params.from);
  if (params.to) search.set("to", params.to);
  if (params.medicineId) search.set("medicine_id", params.medicineId);
  if (params.status) search.set("status", params.status);
  const query = search.toString();
  return apiRequest(`/profiles/${profileId}/doses${query ? `?${query}` : ""}`);
};
export const setDoseStatus = (eventId, status) =>
  apiRequest(`/doses/${eventId}/status`, { method: "POST", body: { status } });