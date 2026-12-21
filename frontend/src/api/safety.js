import { apiRequest } from "./client.js";

export const analyzeSafety = (profileId, lang) =>
  apiRequest(`/profiles/${profileId}/safety/analyze?lang=${lang}`, { method: "POST" });
export const getSafety = (profileId, lang) =>
  apiRequest(`/profiles/${profileId}/safety?lang=${lang}`);
export const reviewIssue = (profileId, kind, fingerprint, note, lang) =>
  apiRequest(`/profiles/${profileId}/issues/review?lang=${lang}`, {
    method: "POST",
    body: { kind, fingerprint, note },
  });
export const reopenIssue = (profileId, fingerprint) =>
  apiRequest(`/profiles/${profileId}/issues/review/${fingerprint}`, { method: "DELETE" });