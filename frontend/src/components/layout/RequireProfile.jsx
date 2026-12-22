import { Navigate, Outlet } from "react-router-dom";
import { useProfile } from "../../context/ProfileContext.jsx";
import { ProgressIndicator } from "../common/ProgressIndicator.jsx";

export function RequireProfile() {
  const { profileId, isLoading } = useProfile();
  if (!profileId) return <Navigate to="/profile" replace />;
  if (isLoading) return <ProgressIndicator />;
  return <Outlet />;
}