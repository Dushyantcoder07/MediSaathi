import { Info, OctagonAlert, Stethoscope, TriangleAlert } from "lucide-react";
import { useLanguage } from "../../context/LanguageContext.jsx";

const INDICATORS = {
  information: { icon: Info, classes: "bg-indicator-information-bg text-indicator-information-fg" },
  caution: { icon: TriangleAlert, classes: "bg-indicator-caution-bg text-indicator-caution-fg" },
  high_priority: { icon: OctagonAlert, classes: "bg-indicator-high-bg text-indicator-high-fg" },
  verification_required: {
    icon: Stethoscope,
    classes: "bg-indicator-verify-bg text-indicator-verify-fg",
  },
};

export function SeverityBadge({ indicator, className = "" }) {
  const { t } = useLanguage();
  const config = INDICATORS[indicator] || INDICATORS.information;
  const Icon = config.icon;
  return (
    <span
      className={`inline-flex min-h-control items-center gap-2 rounded px-3 py-1 text-sm font-bold ${config.classes} ${className}`}
    >
      <Icon aria-hidden="true" size={18} />
      <span>{t(`indicator.${indicator}`)}</span>
    </span>
  );
}