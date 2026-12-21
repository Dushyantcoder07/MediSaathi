import { apiRequest } from "./client.js";

export const getDashboard = (profileId) => apiRequest(`/profiles/${profileId}/dashboard`);