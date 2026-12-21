import { NavLink } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext.jsx";
import { NAV_ITEMS } from "./navigation.js";
import { LanguageSwitcher } from "./LanguageSwitcher.jsx";

export function Header() {
  const { t } = useLanguage();
  return (
    <header className="border-b border-slate-300 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 p-4">
        <NavLink to="/" className="text-xl font-bold text-primary">
          {t("app.name")}
        </NavLink>
        <div className="flex items-center gap-3">
          <LanguageSwitcher />
        </div>
      </div>
      <nav aria-label={t("nav.home")} className="hidden border-t border-slate-200 md:block">
        <ul className="mx-auto flex max-w-6xl flex-wrap gap-1 p-2">
          {NAV_ITEMS.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                className={({ isActive }) =>
                  `block min-h-control rounded px-3 py-2 font-semibold ${
                    isActive ? "bg-blue-100 text-primary" : "text-ink hover:bg-slate-100"
                  }`
                }
              >
                {t(item.key)}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}