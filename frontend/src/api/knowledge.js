import { apiRequest } from "./client.js";

export const getKbMeta = () => apiRequest("/kb/meta");
export const searchKbMedicines = (q) =>
  apiRequest(`/kb/medicines?q=${encodeURIComponent(q)}`);