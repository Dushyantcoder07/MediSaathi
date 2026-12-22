import { apiRequest } from "./client.js";

export const getHealth = () => apiRequest("/health");