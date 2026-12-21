import { apiRequest } from "./client.js";

export const listMedicines = (profileId) => apiRequest(`/profiles/${profileId}/medicines`);
export const updateMedicine = (id, data) =>
  apiRequest(`/medicines/${id}`, { method: "PATCH", body: data });
export const deleteMedicine = (id) => apiRequest(`/medicines/${id}`, { method: "DELETE" });
export const getCandidates = (id) => apiRequest(`/medicines/${id}/candidates`);
export const linkMedicine = (id, kbMedicineId) =>
  apiRequest(`/medicines/${id}/link`, {
    method: "POST",
    body: { kb_medicine_id: kbMedicineId },
  });