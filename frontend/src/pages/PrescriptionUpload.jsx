import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getHealth } from "../api/health.js";
import {
  createManualPrescription,
  deletePrescription,
  listPrescriptions,
  retryPrescription,
  uploadPrescriptions,
} from "../api/prescriptions.js";
import { recordConsent } from "../api/profiles.js";
import { Button, Card, ErrorMessage, Modal, ProgressIndicator } from "../components/common/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";
import { readStorage, writeStorage } from "../utils/storage.js";

const ACTIVE = new Set(["uploaded", "reading_text", "extracting"]);

export function PrescriptionUpload() {
  const { t } = useLanguage();
  const { profileId } = useProfile();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const fileInput = useRef(null);
  const [pendingFiles, setPendingFiles] = useState(null);
  const [noticeOpen, setNoticeOpen] = useState(false);
  const [results, setResults] = useState([]);

  const health = useQuery({ queryKey: ["health"], queryFn: getHealth });
  const prescriptions = useQuery({
    queryKey: ["prescriptions", profileId],
    queryFn: () => listPrescriptions(profileId),
    enabled: Boolean(profileId),
    refetchInterval: (query) =>
      (query.state.data || []).some((p) => ACTIVE.has(p.status)) ? 2000 : false,
  });

  const upload = useMutation({
    mutationFn: (files) => uploadPrescriptions(profileId, files),
    onSuccess: (response) => {
      setResults(response.results);
      queryClient.invalidateQueries({ queryKey: ["prescriptions", profileId] });
    },
  });
  const manual = useMutation({
    mutationFn: () => createManualPrescription(profileId, []),
    onSuccess: (prescription) => navigate(`/review/${prescription.id}`),
  });
  const retry = useMutation({
    mutationFn: (id) => retryPrescription(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["prescriptions", profileId] }),
  });
  const remove = useMutation({
    mutationFn: (id) => deletePrescription(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["prescriptions", profileId] }),
  });

  const startUpload = (files) => {
    if (!files?.length) return;
    if (readStorage("medisaathi.aiNoticeAck") === "yes") {
      upload.mutate(files);
      return;
    }
    setPendingFiles(files);
    setNoticeOpen(true);
  };

  const acknowledge = async () => {
    writeStorage("medisaathi.aiNoticeAck", "yes");
    setNoticeOpen(false);
    try {
      await recordConsent(profileId, "ai");
    } catch {
      // The acknowledgement still applies for this browser.
    }
    if (pendingFiles) upload.mutate(pendingFiles);
    setPendingFiles(null);
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">{t("upload.title")}</h1>
      <Card>
        <div
          className="rounded border-2 border-dashed border-slate-400 p-6 text-center"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            startUpload(Array.from(event.dataTransfer.files));
          }}
        >
          <p className="mb-3 text-lg font-semibold">{t("upload.drop")}</p>
          <p className="mb-4 text-sm">{t("upload.formats")}</p>
          <input
            ref={fileInput}
            type="file"
            multiple
            accept=".jpg,.jpeg,.png,.pdf"
            className="sr-only"
            id="prescription-files"
            onChange={(event) => {
              startUpload(Array.from(event.target.files || []));
              event.target.value = "";
            }}
          />
          <div className="flex flex-wrap justify-center gap-3">
            <Button onClick={() => fileInput.current?.click()} disabled={upload.isPending}>
              {t("upload.drop")}
            </Button>
            <Button variant="secondary" onClick={() => manual.mutate()} disabled={manual.isPending}>
              {t("upload.manual")}
            </Button>
          </div>
          {upload.isPending ? <div className="mt-3"><ProgressIndicator label={t("common.loading")} /></div> : null}
        </div>
        {upload.error ? <div className="mt-3"><ErrorMessage error={upload.error} /></div> : null}
        {manual.error || retry.error || remove.error ? (
          <div className="mt-3"><ErrorMessage error={manual.error || retry.error || remove.error} /></div>
        ) : null}
        {results.length ? (
          <ul className="mt-4 space-y-2">
            {results.map((result, index) => (
              <li key={`${result.filename}-${index}`} className="rounded border p-3">
                <span className="font-semibold">{result.filename}</span>: {result.status}
                {result.message ? ` — ${result.message}` : ""}
              </li>
            ))}
          </ul>
        ) : null}
      </Card>

      <Card title={t("upload.status")}>
        {prescriptions.isLoading ? <ProgressIndicator /> : null}
        {prescriptions.error ? <ErrorMessage error={prescriptions.error} /> : null}
        <ul className="space-y-3">
          {(prescriptions.data || []).map((prescription) => (
            <li key={prescription.id} className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-300 p-3">
              <span>
                <span className="font-semibold">{prescription.original_filename || t("upload.manual")}</span>
                <span className="ml-2 text-sm">{prescription.status}</span>
                {prescription.status_detail ? (
                  <span className="ml-2 text-sm text-slate-700">{prescription.status_detail}</span>
                ) : null}
              </span>
              <span className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => navigate(`/review/${prescription.id}`)}>
                  {t("upload.review")}
                </Button>
                {prescription.status === "failed" || prescription.status === "needs_manual_entry" ? (
                  <Button variant="secondary" onClick={() => retry.mutate(prescription.id)}>
                    {t("upload.retry")}
                  </Button>
                ) : null}
                <Button variant="danger" onClick={() => remove.mutate(prescription.id)}>
                  {t("upload.delete")}
                </Button>
              </span>
            </li>
          ))}
        </ul>
      </Card>

      <Modal
        open={noticeOpen}
        title={t("upload.aiTitle")}
        onClose={() => setNoticeOpen(false)}
        closeLabel={t("common.cancel")}
        actions={<Button onClick={acknowledge}>{t("upload.aiAcknowledge")}</Button>}
      >
        <p>{t("upload.aiNotice")}</p>
        {health.data?.llm_provider ? (
          <p className="mt-2 font-semibold">
            {t("upload.aiProvider")} {health.data.llm_provider}
            {health.data.llm_model ? ` · ${health.data.llm_model}` : ""}
          </p>
        ) : null}
      </Modal>
    </div>
  );
}

export default PrescriptionUpload;