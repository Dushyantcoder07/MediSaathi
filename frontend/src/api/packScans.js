import { apiRequest } from "./client.js";

export const uploadPackScan = (itemId, file) => {
  const form = new FormData();
  form.append("file", file);
  return apiRequest(`/items/${itemId}/pack-scans`, { method: "POST", body: form });
};
export const getPackScan = (id) => apiRequest(`/pack-scans/${id}`);
export const applyPackScan = (id, fields, confirmMismatch = false) =>
  apiRequest(`/pack-scans/${id}/apply`, {
    method: "POST",
    body: { fields, confirm_mismatch: confirmMismatch },
  });