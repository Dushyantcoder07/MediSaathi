import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getDoseHistory, setDoseStatus } from "../api/doses.js";
import { listMedicines } from "../api/medicines.js";
import { Button, Card, ErrorMessage, ProgressIndicator } from "../components/common/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";

export function MedicineHistory() {
  const { t } = useLanguage();
  const { profileId } = useProfile();
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState({ from: "", to: "", medicineId: "", status: "" });
  const medicines = useQuery({
    queryKey: ["medicines", profileId],
    queryFn: () => listMedicines(profileId),
    enabled: Boolean(profileId),
  });
  const query = useQuery({
    queryKey: ["doses", profileId, "history", filters],
    queryFn: () => getDoseHistory(profileId, filters),
    enabled: Boolean(profileId),
  });
  const status = useMutation({
    mutationFn: ({ id, value }) => setDoseStatus(id, value),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["doses", profileId] }),
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">{t("history.title")}</h1>
      <Card>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="font-semibold">
            {t("history.from")}
            <input
              type="date"
              className="mt-1 min-h-control w-full rounded border border-slate-400 p-2"
              value={filters.from}
              onChange={(event) => setFilters((f) => ({ ...f, from: event.target.value }))}
            />
          </label>
          <label className="font-semibold">
            {t("history.to")}
            <input
              type="date"
              className="mt-1 min-h-control w-full rounded border border-slate-400 p-2"
              value={filters.to}
              onChange={(event) => setFilters((f) => ({ ...f, to: event.target.value }))}
            />
          </label>
          <label className="font-semibold">
            {t("history.medicine")}
            <select
              className="mt-1 min-h-control w-full rounded border border-slate-400 p-2"
              value={filters.medicineId}
              onChange={(event) => setFilters((f) => ({ ...f, medicineId: event.target.value }))}
            >
              <option value="">{t("history.all")}</option>
              {(medicines.data || []).map((medicine) => (
                <option key={medicine.id} value={medicine.id}>{medicine.display_name}</option>
              ))}
            </select>
          </label>
          <label className="font-semibold">
            {t("history.status")}
            <select
              className="mt-1 min-h-control w-full rounded border border-slate-400 p-2"
              value={filters.status}
              onChange={(event) => setFilters((f) => ({ ...f, status: event.target.value }))}
            >
              <option value="">{t("history.all")}</option>
              {['pending', 'taken', 'skipped', 'missed'].map((value) => (
                <option key={value} value={value}>{t(`history.${value}`)}</option>
              ))}
            </select>
          </label>
        </div>
      </Card>
      {query.isLoading ? <ProgressIndicator /> : null}
      {query.error ? <ErrorMessage error={query.error} /> : null}
      {status.error ? <ErrorMessage error={status.error} /> : null}
      {query.data?.days.length === 0 ? <p>{t("history.noEvents")}</p> : null}
      <div className="space-y-4">
        {(query.data?.days || []).map((day) => (
          <Card key={day.day} title={day.day}>
            <p className="mb-2 text-sm font-semibold">
              {t("history.taken")}: {day.counts.taken} · {t("history.skipped")}: {day.counts.skipped} ·{" "}
              {t("history.missed")}: {day.counts.missed} · {t("history.pending")}: {day.counts.pending}
            </p>
            <ul className="space-y-2">
              {day.events.map((event) => (
                <li key={event.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 py-2">
                  <span>
                    <span className="font-semibold">{event.medicine_name}</span>
                    {event.dose_text ? ` · ${event.dose_text}` : ""}
                    {" · "}
                    {new Date(event.scheduled_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                    <span className="ml-2 text-sm">{t(`history.${event.status}`)}</span>
                  </span>
                  {event.status === "missed" ? (
                    <span className="block w-full text-sm font-semibold text-red-800">
                      {t("dose.missed_guidance")}
                    </span>
                  ) : null}
                  <span className="flex gap-2">
                    {event.status !== "taken" ? (
                      <Button variant="secondary" disabled={status.isPending} onClick={() => status.mutate({ id: event.id, value: "taken" })}>
                        {t("history.taken")}
                      </Button>
                    ) : null}
                    {event.status !== "skipped" ? (
                      <Button variant="secondary" disabled={status.isPending} onClick={() => status.mutate({ id: event.id, value: "skipped" })}>
                        {t("history.skipped")}
                      </Button>
                    ) : null}
                    {event.status !== "pending" && event.status !== "missed" ? (
                      <Button variant="secondary" disabled={status.isPending} onClick={() => status.mutate({ id: event.id, value: "pending" })}>
                        {t("history.pending")}
                      </Button>
                    ) : null}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </div>
  );
}

export default MedicineHistory;