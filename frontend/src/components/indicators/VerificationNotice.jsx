import { ShieldAlert } from "lucide-react";
import { useLanguage } from "../../context/LanguageContext.jsx";

export function VerificationNotice({ language, text, className = "" }) {
  const { t, ti } = useLanguage();
  const message = text ?? (language ? ti("verification.notice") : t("verification.notice"));
  if (!message) return null;
  return (
    <p className={`flex items-start gap-2 rounded bg-amber-50 p-3 font-semibold text-amber-950 ${className}`}>
      <ShieldAlert aria-hidden="true" className="mt-0.5 shrink-0" size={20} />
      <span>{message}</span>
    </p>
  );
}