import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getDashboard } from "../api/dashboard.js";
import { setDoseStatus } from "../api/doses.js";
import { Button, Card, ErrorMessage, ProgressIndicator, StatCard } from "../components/common/index.js";
import { SeverityBadge } from "../components/indicators/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";
import { useReminders } from "../hooks/useReminders.js";

function DoseRow({ event, onStatus, disabled }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 py-2">
      <span>
        <span className="font-semibold">{event.medicine_name}</span>
        {event.dose_text ? ` · ${event.dose_text}` : ""}
        {event.scheduled_time ? ` · ${new Date(event.scheduled_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}
        <span className="ml-2 text-sm text-slate-700">{event.status}</span>
      </span>
      {event.status === "missed" ? (
        <span className="block w-full text-sm font-semibold text-red-800">
          {t("dose.missed_guidance")}
        </span>
      ) : null}
      {event.status === "pending" ? (
        <span className="flex gap-2">
          <Button variant="secondary" disabled={disabled} onClick={() => onStatus(event.id, "taken")}>
            ✓
          </Button>
          <Button variant="secondary" disabled={disabled} onClick={() => onStatus(event.id, "skipped")}>
            ×
          </Button>
        </span>
      ) : null}
    </li>
  );
}

export function Dashboard() {
  const { t } = useLanguage();
  const { profileId } = useProfile();
  const queryClient = useQueryClient();
  const { due } = useReminders(profileId);
  const query = useQuery({
    queryKey: ["dashboard", profileId],
    queryFn: () => getDashboard(profileId),
    enabled: Boolean(profileId),
  });
  const status = useMutation({
    mutationFn: ({ id, value }) => setDoseStatus(id, value),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dashboard", profileId] });
      queryClient.invalidateQueries({ queryKey: ["doses", profileId] });
    },
  });

  if (query.isLoading) return <ProgressIndicator />;
  if (query.error) return <ErrorMessage error={query.error} />;
  const data = query.data;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>
      {status.error ? <ErrorMessage error={status.error} /> : null}
      {due.length ? (
        <div role="status" aria-live="polite" className="rounded border border-primary bg-blue-50 p-4">
          <p className="font-bold">{t("dashboard.upcoming")}</p>
          <ul>
            {due.map((event) => (
              <li key={event.id}>
                {event.medicine_name} · {event.dose_text}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label={t("dashboard.activeMedicines")} value={data.active_medicine_count} />
        <StatCard label={t("dashboard.prescriptions")} value={data.prescription_count} />
        <StatCard label={t("dashboard.openIssues")} value={data.open_issue_count} />
        <StatCard
          label={t("safety.dataset")}
          value={data.safety_status === "checked" ? "✓" : t("common.notChecked")}
        />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Card title={t("dashboard.duplicates")}>
          <div className="flex flex-wrap gap-2">
            {Object.entries(data.duplicate_counts).map(([indicator, count]) => (
              <span key={indicator} className="flex items-center gap-1">
                <SeverityBadge indicator={indicator} /> {count}
              </span>
            ))}
          </div>
        </Card>
        <Card title={t("dashboard.interactions")}>
          <div className="flex flex-wrap gap-2">
            {Object.entries(data.interaction_counts).map(([indicator, count]) => (
              <span key={indicator} className="flex items-center gap-1">
                <SeverityBadge indicator={indicator} /> {count}
              </span>
            ))}
          </div>
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={t("dashboard.today")}>
          {data.today_events.length ? (
            <ul>
              {data.today_events.map((event) => (
                <DoseRow
                  key={event.id}
                  event={event}
                  disabled={status.isPending}
                  onStatus={(id, value) => status.mutate({ id, value })}
                />
              ))}
            </ul>
          ) : (
            <p>{t("dashboard.noEvents")}</p>
          )}
        </Card>
        <Card title={t("dashboard.upcoming")}>
          {data.upcoming_events.length ? (
            <ul className="space-y-2">
              {data.upcoming_events.map((event) => (
                <li key={event.id}>
                  {event.medicine_name} · {event.dose_text} · {new Date(event.scheduled_time).toLocaleString()}
                </li>
              ))}
            </ul>
          ) : (
            <p>{t("dashboard.noUpcoming")}</p>
          )}
        </Card>
      </div>
      <Card title={t("dashboard.last7")}>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.last_7_days}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="day" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Legend />
              <Bar dataKey="taken" stackId="a" fill="#0B5CAD" name={t("history.taken")} />
              <Bar dataKey="skipped" stackId="a" fill="#A16207" name={t("history.skipped")} />
              <Bar dataKey="missed" stackId="a" fill="#8B0F0F" name={t("history.missed")} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <p className="text-sm text-slate-700">{t("disclaimer")}</p>
    </div>
  );
}

export default Dashboard;