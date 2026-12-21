import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getDueDoses, syncDoses } from "../api/doses.js";

export function useReminders(profileId) {
  const queryClient = useQueryClient();
  const notified = useRef(new Set());

  const sync = useMutation({
    mutationFn: () => syncDoses(profileId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["doses", profileId] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", profileId] });
    },
  });

  useEffect(() => {
    if (!profileId) return undefined;
    sync.mutate();
    const timer = setInterval(() => sync.mutate(), 30000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profileId]);

  const dueQuery = useQuery({
    queryKey: ["doses", profileId, "due"],
    queryFn: () => getDueDoses(profileId),
    enabled: Boolean(profileId),
    refetchInterval: 30000,
  });

  useEffect(() => {
    const due = dueQuery.data || [];
    if (!("Notification" in window)) return;
    for (const event of due) {
      if (notified.current.has(event.id)) continue;
      notified.current.add(event.id);
      if (Notification.permission === "granted") {
        try {
          new Notification(event.medicine_name || "MediSaathi", {
            body: [event.dose_text, event.meal_relation].filter(Boolean).join(" · "),
          });
        } catch {
          // Some browsers only allow notifications from a service worker.
        }
      }
    }
  }, [dueQuery.data]);

  return { due: dueQuery.data || [], sync, isSyncing: sync.isPending };
}