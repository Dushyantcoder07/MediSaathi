import { useLanguage } from "../../context/LanguageContext.jsx";

export function LanguageSwitcher() {
  const { language, setInterface, t } = useLanguage();
  return (
    <label className="flex items-center gap-2 text-sm font-semibold">
      <span className="sr-only">{t("settings.interface")}</span>
      <select
        aria-label={t("settings.interface")}
        className="min-h-control rounded border border-slate-400 bg-white px-2"
        value={language}
        onChange={(event) => setInterface(event.target.value)}
      >
        <option value="en">{t("language.en")}</option>
        <option value="hi">{t("language.hi")}</option>
      </select>
    </label>
  );
}