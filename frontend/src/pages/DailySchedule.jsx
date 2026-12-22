import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { acceptSchedule, getSchedule, proposeSchedule } from "../api/schedule.js";
import { reopenIssue, reviewIssue } from "../api/safety.js";
import { listMedicines } from "../api/medicines.js";
import { getInstructions } from "../api/instructions.js";
import { Button, Card, ErrorMessage, Modal, ProgressIndicator } from "../components/common/index.js";
import { SeverityBadge, VerificationNotice } from "../components/indicators/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";

const SLOT_ORDER = [
  "early_morning",
  "before_breakfast",
  "after_breakfast",
  "afternoon",
  "before_dinner",
  "after_dinner",
  "bedtime",
];

export function DailySchedule() {
  const { t, instructionLanguage } = useLanguage();
  const { profileId } = useProfile();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState(null);
  const query = useQuery({
    queryKey: ["schedule", profileId, instructionLanguage],
    queryFn: () => getSchedule(profileId, instructionLanguage),
    enabled: Boolean(profileId),
  });
  const medicines = useQuery({
    queryKey: ["medicines", profileId],
    queryFn: () => listMedicines(profileId),
    enabled: Boolean(profileId),
  });
  const instructions = useQuery({
    queryKey: ["instructions", profileId, instructionLanguage],
    queryFn: () => getInstructions(profileId, instructionLanguage),
    enabled: Boolean(profileId),
  });
  const medicineName = (id) =>
    medicines.data?.find((medicine) => medicine.id === id)?.display_name || id;
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["schedule", profileId] });
    queryClient.invalidateQueries({ queryKey: ["dashboard", profileId] });
    queryClient.invalidateQueries({ queryKey: ["doses", profileId] });
  };
  const propose = useMutation({
    mutationFn: () => proposeSchedule(profileId, instructionLanguage),
    onSuccess: invalidate,
  });
  const accept = useMutation({
    mutationFn: () => acceptSchedule(query.data.id, instructionLanguage),
    onSuccess: invalidate,
  });
  const review = useMutation({
    mutationFn: (conflict) => reviewIssue(profileId, "schedule", conflict.id, "", instructionLanguage),
    onSuccess: invalidate,
  });
  const reopen = useMutation({
    mutationFn: (conflict) => reopenIssue(profileId, conflict.id),
    onSuccess: invalidate,
  });

  if (query.isLoading) return <ProgressIndicator />;
  if (query.error) return <ErrorMessage error={query.error} />;
  const schedule = query.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">{t("schedule.title")}</h1>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => propose.mutate()} disabled={propose.isPending}>
            {t("schedule.propose")}
          </Button>
          {schedule?.status === "proposed" ? (
            <Button onClick={() => accept.mutate()} disabled={accept.isPending}>
              {t("schedule.accept")}
            </Button>
          ) : null}
        </div>
      </div>
      {propose.error || accept.error ? <ErrorMessage error={propose.error || accept.error} /> : null}
      {review.error || reopen.error ? <ErrorMessage error={review.error || reopen.error} /> : null}
      {!schedule ? <Card><p>{t("schedule.noSchedule")}</p></Card> : null}
      {schedule?.status === "proposed" ? (
        <p className="rounded bg-blue-50 p-3 font-semibold">{t("schedule.proposed")}</p>
      ) : null}
      {schedule?.status === "outdated" ? (
        <p className="rounded bg-amber-50 p-3 font-semibold">{t("schedule.outdated")}</p>
      ) : null}

      {schedule?.conflicts?.length ? (
        <Card title={t("schedule.conflicts")}>
          <ul className="space-y-3">
            {schedule.conflicts.map((conflict) => (
              <li key={conflict.id} className="rounded border border-slate-300 p-3">
                <SeverityBadge indicator="verification_required" />
                <p className="mt-2 font-semibold">{conflict.title || conflict.message_key}</p>
                <VerificationNotice text={conflict.verification_notice} className="mt-2" />
                {conflict.source ? <p className="mt-1 text-sm">{conflict.source}</p> : null}
                <div className="mt-2">
                  {conflict.state === "reviewed" ? (
                    <Button variant="secondary" onClick={() => reopen.mutate(conflict)}>
                      {t("common.reopen")}
                    </Button>
                  ) : (
                    <Button variant="secondary" onClick={() => review.mutate(conflict)}>
                      {t("safety.reviewWith")}
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {schedule ? (
        <div className="space-y-4">
          {SLOT_ORDER.map((slot) => {
            const entries = schedule.entries.filter((entry) => entry.slot === slot);
            if (!entries.length) return null;
            return (
              <section key={slot} aria-label={entries[0].slot_label || slot}>
                <h2 className="mb-2 text-xl font-bold">{entries[0].slot_label || slot}</h2>
                <ul className="grid gap-3 md:grid-cols-2">
                  {entries.map((entry) => (
                    <li key={entry.id}>
                      <button
                        type="button"
                        className="min-h-control w-full rounded border border-slate-300 bg-white p-3 text-left shadow-sm"
                        onClick={() => setSelected(entry)}
                      >
                        <span className="block text-lg font-bold">{entry.medicine_name}</span>
                        <span className="block">
                          {entry.strength || ""} {entry.dose_text || ""} · {entry.clock_time}
                        </span>
                        <span className="block text-sm">
                          {entry.meal_relation_label}
                          {entry.assumed ? ` · ${t("schedule.assumptions")}` : ""}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        {schedule?.unscheduled?.length ? (
          <Card title={t("schedule.unscheduled")}>
            <ul className="list-disc pl-6">
              {schedule.unscheduled.map((item) => (
                <li key={item.medicine_id}>
                  <span className="font-semibold">{item.medicine_name}</span>: {item.reason_text || item.reason_key}
                </li>
              ))}
            </ul>
          </Card>
        ) : null}
        {schedule?.as_needed?.length ? (
          <Card title={t("schedule.asNeeded")}>
            <ul className="list-disc pl-6">
              {schedule.as_needed.map((id) => (
                <li key={id}>{medicineName(id)}</li>
              ))}
            </ul>
          </Card>
        ) : null}
      </div>
      {schedule?.assumptions?.length ? (
        <Card title={t("schedule.assumptions")}>
          <ul className="list-disc pl-6">
            {schedule.assumptions.map((assumption, index) => (
              <li key={`${assumption.message_key}-${assumption.medicine_id}-${index}`}>
                {assumption.text || assumption.message_key}
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Modal
        open={Boolean(selected)}
        title={selected?.medicine_name || ""}
        onClose={() => setSelected(null)}
        closeLabel={t("common.close")}
      >
        {selected ? (
          <div className="space-y-2">
            <p><span className="font-semibold">{t("schedule.basis")}:</span> {selected.basis}</p>
            <p>{selected.strength} {selected.dose_text}</p>
            <p>{selected.meal_relation_label}</p>
            <p>{selected.assumed ? t("schedule.assumptions") : ""}</p>
            {(() => {
              const card = instructions.data?.cards.find(
                (item) => item.medicine_id === selected.medicine_id,
              );
              if (!card) return null;
              return (
                <div className="mt-3 space-y-2 border-t border-slate-300 pt-3">
                  {card.when?.length ? (
                    <p><span className="font-semibold">{card.labels.when}:</span> {card.when.join(", ")}</p>
                  ) : null}
                  <p><span className="font-semibold">{card.labels.food}:</span> {card.food}</p>
                  <p>
                    <span className="font-semibold">{card.labels.purpose}:</span> {card.purpose.text}
                    {card.purpose.notice ? ` · ${card.purpose.notice}` : ""}
                  </p>
                  {card.warnings?.map((warning, index) => (
                    <p key={index}>
                      {warning.text}
                      {warning.notice ? ` · ${warning.notice}` : ""}
                    </p>
                  ))}
                  {card.special_instructions ? (
                    <p>
                      <span className="font-semibold">{card.labels.special_instructions}:</span>{" "}
                      {card.special_instructions.text}
                      {card.special_instructions.notice ? ` · ${card.special_instructions.notice}` : ""}
                      {card.special_instructions.machine_translated
                        ? ` (${card.special_instructions.original})`
                        : ""}
                    </p>
                  ) : null}
                  <p>{card.if_unclear}</p>
                  <VerificationNotice text={card.verification_notice} />
                  {card.marwari_fallback_notice ? (
                    <p className="text-sm text-slate-700">{card.marwari_fallback_notice}</p>
                  ) : null}
                </div>
              );
            })()}
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

export default DailySchedule;