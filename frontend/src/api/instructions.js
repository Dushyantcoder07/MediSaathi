import { apiRequest } from "./client.js";

export const getInstructions = (profileId, lang) =>
  apiRequest(`/profiles/${profileId}/instructions?lang=${lang}`);
export const getPhrases = (lang) => apiRequest(`/phrases?lang=${lang}`);