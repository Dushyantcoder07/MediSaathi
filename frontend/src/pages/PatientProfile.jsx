import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createProfile,
  deleteProfile,
  listProfiles,
  updateProfile,
} from "../api/profiles.js";
import { Button, Card, ErrorMessage, FormField } from "../components/common/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";

const DEFAULTS = {
  name: "",
  age: "",
  weight_kg: "",
  preferred_language: "en",
  interface_language: "en",
  instruction_language: "en",
  allergies: [],
  conditions: [],
  wake_time: "07:00",
  breakfast_time: "08:00",
  lunch_time: "13:00",
  dinner_time: "20:00",
  sleep_time: "22:00",
};

function toForm(profile) {
  if (!profile) return { ...DEFAULTS };
  return {
    ...DEFAULTS,
    ...profile,
    age: String(profile.age ?? ""),
    weight_kg: profile.weight_kg ?? "",
    allergies: [...(profile.allergies || [])],
    conditions: [...(profile.conditions || [])],
  };
}

export function PatientProfile() {
  const { t } = useLanguage();
  const { profileId, setProfileId } = useProfile();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(DEFAULTS);
  const [entry, setEntry] = useState({ allergies: "", conditions: "" });
  const [fieldErrors, setFieldErrors] = useState({});
  const [saved, setSaved] = useState(false);

  const profiles = useQuery({ queryKey: ["profiles"], queryFn: listProfiles });

  useEffect(() => {
    const selected = profiles.data?.find((profile) => profile.id === profileId);
    if (selected) setForm(toForm(selected));
  }, [profiles.data, profileId]);

  const save = useMutation({
    mutationFn: () => {
      const payload = {
        ...form,
        age: Number(form.age),
        weight_kg: form.weight_kg === "" ? null : Number(form.weight_kg),
      };
      return profileId ? updateProfile(profileId, payload) : createProfile(payload);
    },
    onSuccess: (savedProfile) => {
      setSaved(true);
      setFieldErrors({});
      setProfileId(savedProfile.id);
      queryClient.invalidateQueries({ queryKey: ["profiles"] });
      queryClient.invalidateQueries({ queryKey: ["profile", savedProfile.id] });
    },
    onError: (error) => {
      const errors = {};
      for (const field of error.fields || []) errors[field.field] = field.message;
      setFieldErrors(errors);
    },
  });

  const remove = useMutation({
    mutationFn: (id) => deleteProfile(id),
    onSuccess: () => {
      setProfileId(null);
      setForm({ ...DEFAULTS });
      queryClient.invalidateQueries({ queryKey: ["profiles"] });
    },
  });

  const set = (name, value) => setForm((current) => ({ ...current, [name]: value }));
  const addList = (name) => {
    const value = entry[name].trim();
    if (!value) return;
    setForm((current) => ({ ...current, [name]: [...current[name], value] }));
    setEntry((current) => ({ ...current, [name]: "" }));
  };
  const removeList = (name, index) =>
    setForm((current) => ({
      ...current,
      [name]: current[name].filter((_, i) => i !== index),
    }));

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_2fr]">
      <Card title={t("profile.listTitle")}>
        {profiles.isLoading ? <p>{t("common.loading")}</p> : null}
        <ul className="space-y-2">
          {(profiles.data || []).map((profile) => (
            <li key={profile.id}>
              <button
                type="button"
                className={`min-h-control w-full rounded border p-3 text-left font-semibold ${
                  profile.id === profileId ? "border-primary bg-blue-50" : "border-slate-300"
                }`}
                onClick={() => setProfileId(profile.id)}
              >
                {profile.name} · {profile.age}
              </button>
            </li>
          ))}
        </ul>
        <Button className="mt-4" variant="secondary" onClick={() => {
          setProfileId(null);
          setForm({ ...DEFAULTS });
        }}>
          {t("profile.new")}
        </Button>
      </Card>

      <Card title={profileId ? t("profile.title") : t("profile.new")}>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            setSaved(false);
            save.mutate();
          }}
        >
          <FormField label={t("profile.name")} error={fieldErrors.name} required>
            {(id) => (
              <input id={id} className="min-h-control w-full rounded border border-slate-400 p-2"
                value={form.name} onChange={(e) => set("name", e.target.value)} />
            )}
          </FormField>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label={t("profile.age")} error={fieldErrors.age} hint={t("profile.ageHelp")} required>
              {(id) => (
                <input id={id} type="number" min="0" max="120" className="min-h-control w-full rounded border border-slate-400 p-2"
                  value={form.age} onChange={(e) => set("age", e.target.value)} />
              )}
            </FormField>
            <FormField label={t("profile.weight")} error={fieldErrors.weight_kg}>
              {(id) => (
                <input id={id} type="number" min="0" step="0.1" className="min-h-control w-full rounded border border-slate-400 p-2"
                  value={form.weight_kg} onChange={(e) => set("weight_kg", e.target.value)} />
              )}
            </FormField>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <FormField label={t("profile.language")} error={fieldErrors.preferred_language}>
              {(id) => (
                <select id={id} className="min-h-control w-full rounded border border-slate-400 p-2"
                  value={form.preferred_language} onChange={(e) => set("preferred_language", e.target.value)}>
                  <option value="en">{t("language.en")}</option>
                  <option value="hi">{t("language.hi")}</option>
                  <option value="mwr">{t("language.mwr")}</option>
                </select>
              )}
            </FormField>
            <FormField label={t("settings.interface")}>
              {(id) => (
                <select id={id} className="min-h-control w-full rounded border border-slate-400 p-2"
                  value={form.interface_language} onChange={(e) => set("interface_language", e.target.value)}>
                  <option value="en">{t("language.en")}</option>
                  <option value="hi">{t("language.hi")}</option>
                </select>
              )}
            </FormField>
            <FormField label={t("settings.instruction")}>
              {(id) => (
                <select id={id} className="min-h-control w-full rounded border border-slate-400 p-2"
                  value={form.instruction_language} onChange={(e) => set("instruction_language", e.target.value)}>
                  <option value="en">{t("language.en")}</option>
                  <option value="hi">{t("language.hi")}</option>
                  <option value="mwr">{t("language.mwr")}</option>
                </select>
              )}
            </FormField>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[
              ["wake_time", "profile.wake"],
              ["breakfast_time", "profile.breakfast"],
              ["lunch_time", "profile.lunch"],
              ["dinner_time", "profile.dinner"],
              ["sleep_time", "profile.sleep"],
            ].map(([name, key]) => (
              <FormField key={name} label={t(key)} error={fieldErrors[name]} required>
                {(id) => (
                  <input id={id} type="time" className="min-h-control w-full rounded border border-slate-400 p-2"
                    value={form[name]} onChange={(e) => set(name, e.target.value)} />
                )}
              </FormField>
            ))}
          </div>
          {["allergies", "conditions"].map((name) => (
            <div key={name} className="mb-4">
              <label htmlFor={`${name}-entry`} className="mb-1 block font-semibold">
                {t(`profile.${name}`)}
              </label>
              <div className="flex gap-2">
                <input
                  id={`${name}-entry`}
                  className="min-h-control flex-1 rounded border border-slate-400 p-2"
                  value={entry[name]}
                  onChange={(e) => setEntry((current) => ({ ...current, [name]: e.target.value }))}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addList(name);
                    }
                  }}
                />
                <Button type="button" variant="secondary" onClick={() => addList(name)}>
                  {t("profile.addEntry")}
                </Button>
              </div>
              <ul className="mt-2 flex flex-wrap gap-2">
                {form[name].map((value, index) => (
                  <li key={`${value}-${index}`} className="flex items-center gap-2 rounded bg-slate-100 px-2 py-1">
                    {value}
                    <button
                      type="button"
                      aria-label={`${t("common.delete")} ${value}`}
                      className="min-h-control min-w-control text-red-800"
                      onClick={() => removeList(name, index)}
                    >
                      ×
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {save.error && !Object.keys(fieldErrors).length ? <ErrorMessage error={save.error} /> : null}
          {remove.error ? <ErrorMessage error={remove.error} /> : null}
          {saved ? <p role="status" className="mb-3 text-green-800">{t("profile.saved")}</p> : null}
          <div className="flex flex-wrap gap-3">
            <Button type="submit" disabled={save.isPending}>{t("common.save")}</Button>
            {profileId ? (
              <Button
                type="button"
                variant="danger"
                onClick={() => {
                  if (window.confirm(t("common.deleteConfirm"))) remove.mutate(profileId);
                }}
              >
                {t("common.delete")}
              </Button>
            ) : null}
          </div>
        </form>
      </Card>
    </div>
  );
}

export default PatientProfile;