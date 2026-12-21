import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { loadDemo } from "../api/demo.js";
import { Button, Card, ErrorMessage } from "../components/common/index.js";
import { useLanguage } from "../context/LanguageContext.jsx";
import { useProfile } from "../context/ProfileContext.jsx";

export function Landing() {
  const navigate = useNavigate();
  const { t } = useLanguage();
  const { setProfileId } = useProfile();
  const demo = useMutation({
    mutationFn: () => loadDemo(false),
    onSuccess: (result) => {
      setProfileId(result.profile_id);
      navigate("/dashboard");
    },
  });

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="mb-3 text-3xl font-bold">{t("landing.title")}</h1>
      <p className="mb-4 text-lg">{t("landing.intro")}</p>
      <Card>
        <p className="mb-4">{t("landing.privacy")}</p>
        <div className="flex flex-wrap gap-3">
          <Button onClick={() => navigate("/profile")}>{t("common.createProfile")}</Button>
          <Button variant="secondary" onClick={() => demo.mutate()} disabled={demo.isPending}>
            {t("common.loadDemo")}
          </Button>
        </div>
        {demo.error ? <div className="mt-3"><ErrorMessage error={demo.error} /></div> : null}
      </Card>
      <p className="mt-6 rounded bg-slate-100 p-4">{t("disclaimer")}</p>
    </div>
  );
}

export default Landing;