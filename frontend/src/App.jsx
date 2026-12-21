import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { RequireProfile } from "./components/layout/RequireProfile.jsx";
import { Layout } from "./components/layout/Layout.jsx";
import { LanguageProvider } from "./context/LanguageContext.jsx";
import { ProfileProvider } from "./context/ProfileContext.jsx";
import DailySchedule from "./pages/DailySchedule.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Landing from "./pages/Landing.jsx";
import LanguageSettings from "./pages/LanguageSettings.jsx";
import MedicineHistory from "./pages/MedicineHistory.jsx";
import MedicineReview from "./pages/MedicineReview.jsx";
import PatientProfile from "./pages/PatientProfile.jsx";
import PrescriptionUpload from "./pages/PrescriptionUpload.jsx";
import SafetyAnalysis from "./pages/SafetyAnalysis.jsx";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ProfileProvider>
        <LanguageProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<Layout />}>
                <Route index element={<Landing />} />
                <Route path="profile" element={<PatientProfile />} />
                <Route path="settings/language" element={<LanguageSettings />} />
                <Route element={<RequireProfile />}>
                  <Route path="dashboard" element={<Dashboard />} />
                  <Route path="upload" element={<PrescriptionUpload />} />
                  <Route path="review" element={<MedicineReview />} />
                  <Route path="review/:prescriptionId" element={<MedicineReview />} />
                  <Route path="safety" element={<SafetyAnalysis />} />
                  <Route path="schedule" element={<DailySchedule />} />
                  <Route path="history" element={<MedicineHistory />} />
                </Route>
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </LanguageProvider>
      </ProfileProvider>
    </QueryClientProvider>
  );
}