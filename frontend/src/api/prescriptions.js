import { apiRequest, getBaseUrl } from "./client.js";

export const listPrescriptions = (profileId) =>
  apiRequest(`/profiles/${profileId}/prescriptions`);
export const getPrescription = (id) => apiRequest(`/prescriptions/${id}`);
export const getPrescriptionStatus = (id) => apiRequest(`/prescriptions/${id}/status`);
export const uploadPrescriptions = (profileId, files) => {
  const form = new FormData();
  for (const file of files) form.append("files", file);
  return apiRequest(`/profiles/${profileId}/prescriptions`, { method: "POST", body: form });
};
export const createManualPrescription = (profileId, items) =>
  apiRequest(`/profiles/${profileId}/prescriptions/manual`, {
    method: "POST",
    body: { items },
  });
export const retryPrescription = (id) =>
  apiRequest(`/prescriptions/${id}/retry`, { method: "POST" });
export const deletePrescription = (id) =>
  apiRequest(`/prescriptions/${id}`, { method: "DELETE" });
export const pageImageUrl = (id, page) =>
  `${getBaseUrl()}/prescriptions/${id}/pages/${page}.png`;