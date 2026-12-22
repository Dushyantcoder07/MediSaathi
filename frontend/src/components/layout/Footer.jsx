import { useLanguage } from "../../context/LanguageContext.jsx";

export function Footer() {
  const { t } = useLanguage();
  return (
    <footer className="mt-8 border-t border-slate-300 bg-slate-50 p-4 text-sm">
      <p className="mx-auto max-w-6xl">{t("disclaimer")}</p>
    </footer>
  );
}