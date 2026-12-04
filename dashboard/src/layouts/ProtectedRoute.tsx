import { Navigate, Outlet, useLocation } from "react-router-dom";
import { LoadingSkeleton } from "../components/LoadingSkeleton";
import { useAuth } from "../hooks/useAuth";
import { SolarDataProvider } from "../hooks/useSolarData";

export function ProtectedRoute() {
  const { isAuthenticated, checking } = useAuth();
  const location = useLocation();
  if (checking) return <LoadingSkeleton />;
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <SolarDataProvider><Outlet /></SolarDataProvider>;
}
