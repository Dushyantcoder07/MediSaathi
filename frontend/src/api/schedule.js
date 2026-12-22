import { apiRequest } from "./client.js";

export const proposeSchedule = (profileId, lang) =>
  apiRequest(`/profiles/${profileId}/schedule/propose?lang=${lang}`, { method: "POST" });
export const getSchedule = (profileId, lang, view = "current") =>
  apiRequest(`/profiles/${profileId}/schedule?lang=${lang}&view=${view}`);
export const acceptSchedule = (scheduleId, lang) =>
  apiRequest(`/schedule/${scheduleId}/accept?lang=${lang}`, { method: "POST" });