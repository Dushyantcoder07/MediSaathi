import { useState } from "react";
import { Button, Card } from "../components/common/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";

export function LanguageSettings() {
  const { language, instructionLanguage, setInterface, setInstruction, t } = useLanguage();
  const [saved, setSaved] = useState(false);

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold">{t("settings.title")}</h1>
      <Card>
        <label htmlFor="interface-language" className="mb-1 block font-semibold">
          {t("settings.interface")}
        </label>
        <select
          id="interface-language"
          className="min-h-control w-full rounded border border-slate-400 p-2"
          value={language}
          onChange={(event) => {
            setInterface(event.target.value);
            setSaved(true);
          }}
        >
          <option value="en">{t("language.en")}</option>
          <option value="hi">{t("language.hi")}</option>
        </select>
        <label htmlFor="instruction-language" className="mb-1 mt-4 block font-semibold">
          {t("settings.instruction")}
        </label>
        <select
          id="instruction-language"
          className="min-h-control w-full rounded border border-slate-400 p-2"
          value={instructionLanguage}
          onChange={(event) => {
            setInstruction(event.target.value);
            setSaved(true);
          }}
        >
          <option value="en">{t("language.en")}</option>
          <option value="hi">{t("language.hi")}</option>
          <option value="mwr">{t("language.mwr")}</option>
        </select>
        {saved ? <p role="status" className="mt-3 text-green-800">{t("settings.saved")}</p> : null}
      </Card>
      <Card>
        <p>{t("reminder.browserOnly")}</p>
        {"Notification" in window && Notification.permission === "default" ? (
          <Button className="mt-3" variant="secondary" onClick={() => Notification.requestPermission()}>
            {t("common.confirm")}
          </Button>
        ) : null}
      </Card>
    </div>
  );
}

export default LanguageSettings;