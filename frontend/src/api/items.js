import { apiRequest } from "./client.js";

export const listItems = (prescriptionId) =>
  apiRequest(`/prescriptions/${prescriptionId}/items`);
export const addItem = (prescriptionId, fields) =>
  apiRequest(`/prescriptions/${prescriptionId}/items`, {
    method: "POST",
    body: { fields },
  });
export const patchItem = (id, { edits = {}, confirm = [] }) =>
  apiRequest(`/items/${id}`, { method: "PATCH", body: { edits, confirm } });
export const deleteItem = (id) => apiRequest(`/items/${id}`, { method: "DELETE" });
export const acceptItem = (id) => apiRequest(`/items/${id}/accept`, { method: "POST" });
export const lookupKnowledge = (id) => apiRequest(`/items/${id}/lookup`, { method: "POST" });
export const lookupWeb = (id) => apiRequest(`/items/${id}/lookup/web`, { method: "POST" });
export const applySuggestion = (itemId, suggestionId, fields) =>
  apiRequest(`/items/${itemId}/suggestions/${suggestionId}/apply`, {
    method: "POST",
    body: { fields },
  });