import { Outlet } from "react-router-dom";
import { useLanguage } from "../../context/LanguageContext.jsx";
import { Footer } from "./Footer.jsx";
import { Header } from "./Header.jsx";
import { PrimaryNav } from "./PrimaryNav.jsx";

export function Layout() {
  const { t } = useLanguage();
  return (
    <div className="min-h-screen bg-surface pb-24 text-ink md:pb-0">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:p-3 focus:text-primary"
      >
        {t("common.continue")}
      </a>
      <Header />
      <main id="main-content" className="mx-auto max-w-6xl p-4">
        <Outlet />
      </main>
      <Footer />
      <PrimaryNav />
    </div>
  );
}