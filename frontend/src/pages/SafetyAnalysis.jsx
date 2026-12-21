import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  analyzeSafety,
  getSafety,
  reopenIssue,
  reviewIssue,
} from "../api/safety.js";
import { Button, Card, ErrorMessage, Modal, ProgressIndicator } from "../components/common/index.js";
import { SeverityBadge, VerificationNotice } from "../components/indicators/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";

function FindingCard({ finding, onReview, onReopen, busy }) {
  const { t } = useLanguage();
  const [noteOpen, setNoteOpen] = useState(false);
  const [note, setNote] = useState("");
  return (
    <li className="rounded border border-slate-300 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <SeverityBadge indicator={finding.indicator} />
          <h3 className="mt-2 text-lg font-bold">{finding.title || finding.message_key}</h3>
        </div>
        <span className="text-sm font-semibold">
          {finding.state === "reviewed" ? t("common.reviewed") : t("common.open")}
        </span>
      </div>
      {finding.label ? <p className="mt-1 font-semibold">{finding.label}</p> : null}
      {finding.explanation_text ? <p className="mt-2">{finding.explanation_text}</p> : null}
      {finding.explanation_notice ? (
        <p className="mt-1 text-sm text-slate-700">{finding.explanation_notice}</p>
      ) : null}
      {finding.verification_notice ? (
        <VerificationNotice text={finding.verification_notice} className="mt-2" />
      ) : null}
      {finding.source ? <p className="mt-2 text-sm">{finding.source}</p> : null}
      {finding.review_note ? <p className="mt-1 text-sm">{t("common.note")}: {finding.review_note}</p> : null}
      <div className="mt-3">
        {finding.state === "reviewed" ? (
          <Button variant="secondary" disabled={busy} onClick={() => onReopen(finding)}>
            {t("common.reopen")}
          </Button>
        ) : (
          <Button variant="secondary" disabled={busy} onClick={() => setNoteOpen(true)}>
            {t("safety.reviewWith")}
          </Button>
        )}
      </div>
      <Modal
        open={noteOpen}
        title={t("safety.reviewWith")}
        onClose={() => setNoteOpen(false)}
        closeLabel={t("common.cancel")}
        actions={
          <Button
            onClick={() => {
              onReview(finding, note);
              setNoteOpen(false);
            }}
          >
            {t("common.confirm")}
          </Button>
        }
      >
        <label htmlFor={`note-${finding.id}`} className="mb-1 block font-semibold">
          {t("common.note")} ({t("common.optional")})
        </label>
        <textarea
          id={`note-${finding.id}`}
          className="min-h-control w-full rounded border border-slate-400 p-2"
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </Modal>
    </li>
  );
}

export function SafetyAnalysis() {
  const { t, instructionLanguage } = useLanguage();
  const { profileId } = useProfile();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["safety", profileId, instructionLanguage],
    queryFn: () => getSafety(profileId, instructionLanguage),
    enabled: Boolean(profileId),
  });
  const analyze = useMutation({
    mutationFn: () => analyzeSafety(profileId, instructionLanguage),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["safety", profileId] }),
  });
  const review = useMutation({
    mutationFn: ({ finding, note }) =>
      reviewIssue(profileId, "safety", finding.id, note, instructionLanguage),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["safety", profileId] }),
  });
  const reopen = useMutation({
    mutationFn: (finding) => reopenIssue(profileId, finding.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["safety", profileId] }),
  });

  if (query.isLoading) return <ProgressIndicator />;
  if (query.error) return <ErrorMessage error={query.error} />;
  const data = query.data;
  const open = data.findings.filter((finding) => finding.state === "open");
  const reviewed = data.findings.filter((finding) => finding.state === "reviewed");
  const hasInteraction = data.findings.some((finding) => finding.type === "interaction");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">{t("safety.title")}</h1>
        <Button onClick={() => analyze.mutate()} disabled={analyze.isPending}>
          {t("common.retry")}
        </Button>
      </div>
      {data.dataset_label ? (
        <p className="text-sm">{t("safety.dataset")}: {data.dataset_label}</p>
      ) : null}
      {analyze.error ? <ErrorMessage error={analyze.error} /> : null}
      {review.error || reopen.error ? <ErrorMessage error={review.error || reopen.error} /> : null}
      {data.status === "not_checked" ? <p>{t("common.notChecked")}</p> : null}
      {data.status === "checked" && data.findings.length === 0 ? (
        <Card>
          <p>
            {t("safety.noFindings")}
            {data.dataset_label ? ` (${data.dataset_label})` : ""}
          </p>
        </Card>
      ) : null}
      {!hasInteraction && data.status === "checked" ? (
        <Card>
          <p>
            {t("safety.noInteractions")}
            {data.dataset_label ? ` (${data.dataset_label})` : ""}
          </p>
        </Card>
      ) : null}

      <Card title={t("safety.openIssues")}>
        {open.length ? (
          <ul className="space-y-3">
            {open.map((finding) => (
              <FindingCard
                key={finding.id}
                finding={finding}
                busy={review.isPending || reopen.isPending}
                onReview={(current, note) => review.mutate({ finding: current, note })}
                onReopen={(current) => reopen.mutate(current)}
              />
            ))}
          </ul>
        ) : (
          <p>{t("common.none")}</p>
        )}
      </Card>

      {reviewed.length ? (
        <Card title={t("safety.reviewedIssues")}>
          <ul className="space-y-3">
            {reviewed.map((finding) => (
              <FindingCard
                key={finding.id}
                finding={finding}
                busy={review.isPending || reopen.isPending}
                onReview={(current, note) => review.mutate({ finding: current, note })}
                onReopen={(current) => reopen.mutate(current)}
              />
            ))}
          </ul>
        </Card>
      ) : null}

      {data.unchecked_allergies.length ? (
        <Card title={t("safety.uncheckedAllergies")}>
          <ul className="list-disc pl-6">
            {data.unchecked_allergies.map((allergy) => (
              <li key={allergy}>{allergy}</li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card title={t("safety.coverage")}>
        <p className="font-semibold">{t("safety.noDoseLimit")}</p>
        <p>{data.coverage.ingredients_without_dose_limit.join(", ") || t("common.none")}</p>
        <p className="mt-2 font-semibold">{t("safety.noInteractionRule")}</p>
        <p>{data.coverage.ingredients_without_interaction_rules.join(", ") || t("common.none")}</p>
      </Card>
      <p className="text-sm text-slate-700">{t("disclaimer")}</p>
    </div>
  );
}

export default SafetyAnalysis;