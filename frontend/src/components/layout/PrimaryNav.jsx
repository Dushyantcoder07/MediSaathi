import { NavLink } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext.jsx";
import { NAV_ITEMS } from "./navigation.js";

export function PrimaryNav() {
  const { t } = useLanguage();
  return (
    <nav
      aria-label={t("nav.home")}
      className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-300 bg-white md:hidden"
    >
      <ul className="grid grid-cols-4">
        {NAV_ITEMS.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              className={({ isActive }) =>
                `flex min-h-control flex-col items-center justify-center px-1 py-2 text-center text-xs font-semibold ${
                  isActive ? "text-primary" : "text-ink"
                }`
              }
            >
              {t(item.key)}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}