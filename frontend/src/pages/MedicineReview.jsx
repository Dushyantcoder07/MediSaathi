import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  acceptItem,
  addItem,
  applySuggestion,
  deleteItem,
  listItems,
  lookupKnowledge,
  lookupWeb,
  patchItem,
} from "../api/items.js";
import { getCandidates, linkMedicine, listMedicines, updateMedicine } from "../api/medicines.js";
import { applyPackScan, uploadPackScan } from "../api/packScans.js";
import { getPrescription, listPrescriptions, pageImageUrl } from "../api/prescriptions.js";
import { recordConsent } from "../api/profiles.js";
import { Button, Card, ErrorMessage, Modal, ProgressIndicator } from "../components/common/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";
import { readStorage, writeStorage } from "../utils/storage.js";

const FIELD_NAMES = [
  "medicine_name",
  "brand_name",
  "manufacturer",
  "active_ingredient",
  "strength",
  "dosage_form",
  "dose_quantity",
  "frequency",
  "meal_relation_text",
  "duration",
  "special_instructions",
  "doctor_name",
];

const LABELS = {
  medicine_name: "Medicine name",
  brand_name: "Brand name",
  manufacturer: "Manufacturer",
  active_ingredient: "Active ingredient",
  strength: "Strength",
  dosage_form: "Dosage form",
  dose_quantity: "Dose per intake",
  frequency: "Frequency",
  meal_relation_text: "Food timing",
  duration: "Duration",
  special_instructions: "Special instructions",
  doctor_name: "Doctor",
};

const PROVENANCE = {
  Prescription: "Prescription",
  Pack_Scan: "Pack photo",
  Knowledge_Base: "Knowledge base",
  Web_Lookup: "Web lookup",
  User_Entered: "Entered by you",
};

function fieldValue(fields, name) {
  return fields?.[name]?.value ?? "";
}

function ItemEditor({ item, busy, onSave, onDelete, onAccept, onFind, onWeb, onPack }) {
  const { t } = useLanguage();
  const [values, setValues] = useState({});
  const [dirty, setDirty] = useState(new Set());

  useEffect(() => {
    const initial = {};
    for (const name of FIELD_NAMES) initial[name] = fieldValue(item.fields, name);
    setValues(initial);
    setDirty(new Set());
  }, [item]);

  const needsAttention = useMemo(
    () =>
      FIELD_NAMES.filter(
        (name) => item.fields?.[name]?.uncertain && !item.fields?.[name]?.confirmed,
      ),
    [item],
  );
  const nameMissing = !fieldValue(item.fields, "medicine_name").trim();
  const accepted = item.state === "accepted";

  const save = () => {
    const edits = {};
    for (const name of dirty) edits[name] = values[name] === "" ? null : values[name];
    onSave(item.id, { edits, confirm: [] });
  };
  const confirm = (name) => onSave(item.id, { edits: {}, confirm: [name] });

  return (
    <Card className="mb-4">
      {accepted ? (
        <p className="mb-3 font-bold text-green-800">{t("common.accept")}</p>
      ) : null}
      <div className="grid gap-4 md:grid-cols-2">
        {FIELD_NAMES.map((name) => {
          const field = item.fields?.[name];
          const uncertain = field?.uncertain && !field?.confirmed;
          return (
            <div key={name}>
              <label htmlFor={`${item.id}-${name}`} className="mb-1 block font-semibold">
                {LABELS[name]}
              </label>
              {name === "meal_relation_text" ? (
                <select
                  id={`${item.id}-${name}`}
                  disabled={accepted}
                  className="min-h-control w-full rounded border border-slate-400 p-2"
                  value={values[name] ?? ""}
                  onChange={(event) => {
                    setValues((current) => ({ ...current, [name]: event.target.value }));
                    setDirty((current) => new Set(current).add(name));
                  }}
                >
                  <option value="">—</option>
                  <option value="before food">{t("meal.Before_Food")}</option>
                  <option value="after food">{t("meal.After_Food")}</option>
                  <option value="with food">{t("meal.With_Food")}</option>
                  <option value="empty stomach">{t("meal.Empty_Stomach")}</option>
                  <option value="at bedtime">{t("meal.At_Bedtime")}</option>
                  <option value="with or without food">{t("meal.No_Food_Restriction")}</option>
                </select>
              ) : (
                <>
                  <input
                    id={`${item.id}-${name}`}
                    disabled={accepted}
                    list={`${item.id}-${name}-options`}
                    className={`min-h-control w-full rounded border p-2 ${
                      uncertain ? "border-amber-700 bg-amber-50" : "border-slate-400"
                    }`}
                    value={values[name] ?? ""}
                    onChange={(event) => {
                      setValues((current) => ({ ...current, [name]: event.target.value }));
                      setDirty((current) => new Set(current).add(name));
                    }}
                  />
                  {["dose_quantity", "frequency", "duration"].includes(name) ? (
                    <datalist id={`${item.id}-${name}-options`}>
                      {(name === "frequency"
                        ? ["1-0-1", "1-1-1", "OD", "BD", "TDS", "QID", "HS", "SOS", "twice daily", "every 8 hours"]
                        : name === "dose_quantity"
                          ? ["1", "1/2", "½", "1 tablet", "2 tablets", "5 ml"]
                          : ["5 days", "2 weeks", "1 month", "ongoing", "continue"]
                      ).map((option) => (
                        <option key={option} value={option} />
                      ))}
                    </datalist>
                  ) : null}
                </>
              )}
              <div className="mt-1 flex flex-wrap items-center gap-2 text-sm">
                {uncertain ? (
                  <>
                    <span className="font-bold text-amber-900">⚠ {t("review.uncertain")}</span>
                    <button
                      type="button"
                      className="min-h-control rounded px-2 font-semibold text-primary underline"
                      onClick={() => confirm(name)}
                    >
                      {t("common.confirm")}
                    </button>
                  </>
                ) : null}
                {field?.provenance ? (
                  <span className="rounded bg-slate-100 px-2 py-1">
                    {t("review.provenance")}: {PROVENANCE[field.provenance] || field.provenance}
                    {field.source_url ? (
                      <>
                        {" "}
                        <a className="text-primary underline" href={field.source_url} target="_blank" rel="noreferrer">
                          ↗
                        </a>
                      </>
                    ) : null}
                    {field.retrieved_at ? ` · ${new Date(field.retrieved_at).toLocaleDateString()}` : ""}
                    {field.source_snippet ? ` · ${field.source_snippet}` : ""}
                    {["Knowledge_Base", "Web_Lookup", "Pack_Scan"].includes(field.provenance)
                      ? ` · ${t("review.comparePack")}`
                      : ""}
                  </span>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
      {needsAttention.length || nameMissing ? (
        <div className="mt-3 rounded bg-amber-50 p-3" role="alert">
          <p className="font-semibold">{t("review.acceptBlocked")}</p>
          <ul className="list-disc pl-6">
            {nameMissing ? <li>{LABELS.medicine_name}</li> : null}
            {needsAttention.map((name) => (
              <li key={name}>{LABELS[name]}</li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="mt-4 flex flex-wrap gap-2">
        {!accepted ? (
          <>
            <Button onClick={save} disabled={busy || !dirty.size}>
              {t("common.save")}
            </Button>
            <Button variant="secondary" onClick={() => onFind(item)} disabled={busy}>
              {t("review.findDetails")}
            </Button>
            <Button variant="secondary" onClick={() => onWeb(item)} disabled={busy}>
              {t("review.lookupOnline")}
            </Button>
            <Button variant="secondary" onClick={() => onPack(item)} disabled={busy}>
              {t("review.scanPack")}
            </Button>
            <Button
              onClick={() => onAccept(item)}
              disabled={busy || needsAttention.length > 0 || nameMissing}
            >
              {t("review.accept")}
            </Button>
          </>
        ) : null}
        <Button variant="danger" onClick={() => onDelete(item.id)} disabled={busy}>
          {t("common.delete")}
        </Button>
      </div>
    </Card>
  );
}

function MedicineRow({ medicine, onChanged }) {
  const { t } = useLanguage();
  const [note, setNote] = useState(medicine.monitoring_note || "");
  const [candidates, setCandidates] = useState(null);
  const update = useMutation({
    mutationFn: (data) => updateMedicine(medicine.id, data),
    onSuccess: onChanged,
  });
  const loadCandidates = useMutation({
    mutationFn: () => getCandidates(medicine.id),
    onSuccess: setCandidates,
  });
  const link = useMutation({
    mutationFn: (kbId) => linkMedicine(medicine.id, kbId),
    onSuccess: () => {
      setCandidates(null);
      onChanged();
    },
  });
  return (
    <li className="rounded border border-slate-300 p-3">
      <p className="font-bold">
        {medicine.display_name} · {medicine.match_type || ""}
      </p>
      <label className="mt-2 block font-semibold" htmlFor={`note-${medicine.id}`}>
        {t("review.monitoringNote")}
      </label>
      <div className="flex gap-2">
        <input
          id={`note-${medicine.id}`}
          className="min-h-control flex-1 rounded border border-slate-400 p-2"
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        <Button variant="secondary" onClick={() => update.mutate({ monitoring_note: note })}>
          {t("common.save")}
        </Button>
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button
          variant="secondary"
          onClick={() => update.mutate({ active: !medicine.active })}
        >
          {medicine.active ? t("review.inactive") : t("review.active")}
        </Button>
        {medicine.match_type === "candidates" ? (
          <Button variant="secondary" onClick={() => loadCandidates.mutate()}>
            {t("review.candidates")}
          </Button>
        ) : null}
      </div>
      {candidates ? (
        <ul className="mt-2 space-y-2">
          {candidates.candidates.map((candidate) => (
            <li key={candidate.kb_medicine_id}>
              <button
                type="button"
                className="min-h-control w-full rounded border border-slate-300 p-2 text-left"
                onClick={() => link.mutate(candidate.kb_medicine_id)}
              >
                {candidate.brand_name} · {candidate.manufacturer || ""} · {candidate.score}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

export function MedicineReview() {
  const { t } = useLanguage();
  const { profileId } = useProfile();
  const { prescriptionId } = useParams();
  const queryClient = useQueryClient();
  const [lookup, setLookup] = useState(null);
  const [webNotice, setWebNotice] = useState(null);
  const [pack, setPack] = useState(null);
  const [packItemId, setPackItemId] = useState(null);
  const [packPreview, setPackPreview] = useState(null);
  const [packSelection, setPackSelection] = useState([]);
  const [packMismatchConfirmed, setPackMismatchConfirmed] = useState(false);

  const prescriptions = useQuery({
    queryKey: ["prescriptions", profileId],
    queryFn: () => listPrescriptions(profileId),
    enabled: Boolean(profileId),
  });
  const prescription = useQuery({
    queryKey: ["prescription", prescriptionId],
    queryFn: () => getPrescription(prescriptionId),
    enabled: Boolean(prescriptionId),
  });
  const items = useQuery({
    queryKey: ["items", prescriptionId],
    queryFn: () => listItems(prescriptionId),
    enabled: Boolean(prescriptionId),
  });
  const medicines = useQuery({
    queryKey: ["medicines", profileId],
    queryFn: () => listMedicines(profileId),
    enabled: Boolean(profileId),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["items", prescriptionId] });
    queryClient.invalidateQueries({ queryKey: ["medicines", profileId] });
    queryClient.invalidateQueries({ queryKey: ["dashboard", profileId] });
    queryClient.invalidateQueries({ queryKey: ["safety", profileId] });
  };

  const patch = useMutation({
    mutationFn: ({ id, changes }) => patchItem(id, changes),
    onSuccess: invalidate,
  });
  const accept = useMutation({ mutationFn: (id) => acceptItem(id), onSuccess: invalidate });
  const remove = useMutation({ mutationFn: (id) => deleteItem(id), onSuccess: invalidate });
  const add = useMutation({
    mutationFn: () => addItem(prescriptionId, {}),
    onSuccess: invalidate,
  });
  const find = useMutation({
    mutationFn: (item) => lookupKnowledge(item.id),
    onSuccess: (data, item) => setLookup({ item, suggestions: data.suggestions }),
  });
  const web = useMutation({
    mutationFn: (item) => lookupWeb(item.id),
    onSuccess: (data, item) => setLookup({ item, suggestions: data.suggestions }),
  });
  const apply = useMutation({
    mutationFn: ({ itemId, suggestionId }) => applySuggestion(itemId, suggestionId, null),
    onSuccess: () => {
      setLookup(null);
      invalidate();
    },
  });
  const uploadPack = useMutation({
    mutationFn: ({ itemId, file }) => uploadPackScan(itemId, file),
    onSuccess: (data, variables) => {
      setPack(data);
      setPackItemId(variables.itemId);
      setPackPreview(
        typeof URL !== "undefined" && URL.createObjectURL
          ? URL.createObjectURL(variables.file)
          : null,
      );
      setPackSelection(Object.keys(data.extracted || {}));
      setPackMismatchConfirmed(false);
    },
  });
  const applyPack = useMutation({
    mutationFn: () => applyPackScan(pack.id, packSelection, packMismatchConfirmed),
    onSuccess: () => {
      if (packPreview && typeof URL !== "undefined" && URL.revokeObjectURL) {
          URL.revokeObjectURL(packPreview);
        }
      setPackPreview(null);
      setPack(null);
      invalidate();
    },
  });

  const startWeb = (item) => {
    const run = async () => {
      // Consent is stored per profile, so record it even when this browser has
      // already acknowledged the notice for another profile.
      try {
        await recordConsent(profileId, "web");
      } catch {
        // acknowledgement is kept in this browser
      }
      web.mutate(item);
    };
    if (readStorage("medisaathi.webNoticeAck") === "yes") {
      run();
      return;
    }
    setWebNotice(item);
  };
  const acknowledgeWeb = async () => {
    writeStorage("medisaathi.webNoticeAck", "yes");
    const item = webNotice;
    setWebNotice(null);
    try {
      await recordConsent(profileId, "web");
    } catch {
      // acknowledgement is kept in this browser
    }
    web.mutate(item);
  };

  if (!prescriptionId) {
    return (
      <div>
        <h1 className="mb-4 text-2xl font-bold">{t("review.title")}</h1>
        <Card>
          <ul className="space-y-2">
            {(prescriptions.data || []).map((p) => (
              <li key={p.id}>
                <Link className="text-primary underline" to={`/review/${p.id}`}>
                  {p.original_filename || t("upload.manual")} · {p.status}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">{t("review.title")}</h1>
      {items.isLoading ? <ProgressIndicator /> : null}
      {items.error ? <ErrorMessage error={items.error} /> : null}
      {accept.error ? <ErrorMessage error={accept.error} /> : null}
      {remove.error || add.error ? <ErrorMessage error={remove.error || add.error} /> : null}
      {find.error || web.error ? <ErrorMessage error={find.error || web.error} /> : null}
      {uploadPack.error ? <ErrorMessage error={uploadPack.error} /> : null}
      {applyPack.error ? <ErrorMessage error={applyPack.error} /> : null}
      {apply.error ? <ErrorMessage error={apply.error} /> : null}
      {patch.error ? <ErrorMessage error={patch.error} /> : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <div>
          <Card title={t("review.original")}>
            {prescription.data?.page_count ? (
              <div className="space-y-3">
                {Array.from({ length: prescription.data.page_count }, (_, index) => (
                  <img
                    key={index}
                    src={pageImageUrl(prescriptionId, index + 1)}
                    alt={`${t("review.original")} ${index + 1}`}
                    className="w-full rounded border"
                  />
                ))}
              </div>
            ) : (
              <p>{t("common.none")}</p>
            )}
            <h3 className="mt-4 font-bold">{t("review.ocrText")}</h3>
            <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded bg-slate-100 p-3 text-sm">
              {(prescription.data?.ocr_pages || []).map((page) => page.text).join("\n")}
            </pre>
          </Card>
        </div>
        <div>
          {(items.data || []).length === 0 && !items.isLoading ? (
            <p>{t("review.noItems")}</p>
          ) : null}
          {(items.data || []).map((item) => (
            <ItemEditor
              key={item.id}
              item={item}
              busy={patch.isPending || accept.isPending}
              onSave={(id, changes) => patch.mutate({ id, changes })}
              onDelete={(id) => remove.mutate(id)}
              onAccept={(current) => accept.mutate(current.id)}
              onFind={(current) => find.mutate(current)}
              onWeb={(current) => startWeb(current)}
              onPack={(current) => {
                const input = document.createElement("input");
                input.type = "file";
                input.accept = ".jpg,.jpeg,.png";
                input.onchange = () => {
                  const file = input.files?.[0];
                  if (file) uploadPack.mutate({ itemId: current.id, file });
                };
                input.click();
              }}
            />
          ))}
          <Button variant="secondary" onClick={() => add.mutate()}>
            {t("review.addItem")}
          </Button>
        </div>
      </div>

      <Card title={t("nav.review")}>
        <ul className="space-y-3">
          {(medicines.data || []).map((medicine) => (
            <MedicineRow
              key={medicine.id}
              medicine={medicine}
              onChanged={() => {
                invalidate();
                queryClient.invalidateQueries({ queryKey: ["medicines", profileId] });
              }}
            />
          ))}
        </ul>
      </Card>

      <Modal
        open={Boolean(lookup)}
        title={t("review.suggestions")}
        onClose={() => setLookup(null)}
        closeLabel={t("common.close")}
      >
        {lookup?.suggestions?.length ? (
          <>
            <p className="mb-3">{t("review.selectSuggestion")}</p>
            <ul className="space-y-2">
              {lookup.suggestions.map((suggestion) => (
                <li key={suggestion.id} className="rounded border p-3">
                  <p className="font-semibold">
                    {suggestion.payload.brand_name || ""} · {suggestion.match_score ?? ""}
                  </p>
                  <p className="text-sm">
                    {suggestion.payload.ingredients
                      ?.map((ingredient) => `${ingredient.name} ${ingredient.strength || ""}`)
                      .join(", ")}
                  </p>
                  {suggestion.source_url ? (
                    <a className="text-sm text-primary underline" href={suggestion.source_url} target="_blank" rel="noreferrer">
                      {suggestion.source_url}
                    </a>
                  ) : null}
                  <div className="mt-2">
                    <Button onClick={() => apply.mutate({ itemId: lookup.item.id, suggestionId: suggestion.id })}>
                      {t("common.apply")}
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p>{t("review.noSuggestions")}</p>
        )}
      </Modal>

      <Modal
        open={Boolean(webNotice)}
        title={t("review.lookupOnline")}
        onClose={() => setWebNotice(null)}
        closeLabel={t("common.cancel")}
        actions={<Button onClick={acknowledgeWeb}>{t("review.webAcknowledge")}</Button>}
      >
        <p>{t("review.webNotice")}</p>
      </Modal>

      <Modal
        open={Boolean(pack)}
        title={t("review.scanPack")}
        onClose={() => {
          if (packPreview && typeof URL !== "undefined" && URL.revokeObjectURL) {
          URL.revokeObjectURL(packPreview);
        }
          setPackPreview(null);
          setPack(null);
        }}
        closeLabel={t("common.cancel")}
        actions={
          <Button
            onClick={() => applyPack.mutate()}
            disabled={!packSelection.length || (pack?.name_mismatch && !packMismatchConfirmed)}
          >
            {t("review.applySelected")}
          </Button>
        }
      >
        {packPreview ? (
          <img src={packPreview} alt={t("review.scanPack")} className="mb-3 max-h-64 rounded border" />
        ) : null}
        {pack ? (
          <div className="mb-3 overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr>
                  <th className="border border-slate-300 p-2 text-left">{t("review.provenance")}</th>
                  <th className="border border-slate-300 p-2 text-left">{t("common.edit")}</th>
                  <th className="border border-slate-300 p-2 text-left">{t("review.scanPack")}</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(pack.extracted || {}).map(([name, field]) => {
                  const current = items.data?.find((item) => item.id === packItemId)?.fields?.[name]?.value;
                  return (
                    <tr key={name}>
                      <td className="border border-slate-300 p-2 font-semibold">{LABELS[name] || name}</td>
                      <td className="border border-slate-300 p-2">{current || "—"}</td>
                      <td className="border border-slate-300 p-2">{field.value || "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : null}
        {pack?.name_mismatch ? (
          <div className="mb-3 rounded bg-amber-50 p-3">
            <p className="font-semibold">{t("review.packMismatch")}</p>
            <label className="mt-2 flex items-center gap-2">
              <input
                type="checkbox"
                checked={packMismatchConfirmed}
                onChange={(event) => setPackMismatchConfirmed(event.target.checked)}
              />
              {t("common.confirm")}
            </label>
          </div>
        ) : null}
        <p className="mb-2">{t("review.confirmPack")}</p>
        <ul className="space-y-2">
          {Object.entries(pack?.extracted || {}).map(([name, field]) => (
            <li key={name}>
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={packSelection.includes(name)}
                  onChange={(event) =>
                    setPackSelection((current) =>
                      event.target.checked
                        ? [...current, name]
                        : current.filter((value) => value !== name),
                    )
                  }
                />
                <span>
                  <span className="font-semibold">{LABELS[name] || name}:</span> {field.value || "—"}
                  {field.uncertain ? ` · ${t("review.uncertain")}` : ""}
                </span>
              </label>
            </li>
          ))}
        </ul>
      </Modal>
    </div>
  );
}

export default MedicineReview;