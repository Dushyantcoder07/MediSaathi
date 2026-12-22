import { apiRequest } from "./client.js";

export const loadDemo = (accept = false) =>
  apiRequest(`/demo/load?accept=${accept ? "true" : "false"}`, { method: "POST" });