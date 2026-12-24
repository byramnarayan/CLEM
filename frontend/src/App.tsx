import { Navigate, Route, Routes } from "react-router";
import { useAuth } from "./auth/AuthContext";
import { Shell } from "./components/layout/Shell";
import { CasePage } from "./pages/case/CasePage";
import { ChecksPage } from "./pages/checks/ChecksPage";
import { ExceptionsPage } from "./pages/exceptions/ExceptionsPage";
import { FeedsPage } from "./pages/feeds/FeedsPage";
import { LearningPage } from "./pages/learning/LearningPage";
import { LoginPage } from "./pages/login/LoginPage";
import { PositionPage } from "./pages/position/PositionPage";
import { ProofPage } from "./pages/proof/ProofPage";
import { SettingsPage } from "./pages/settings/SettingsPage";
import { StressPage } from "./pages/stress/StressPage";
import { ValuePage } from "./pages/value/ValuePage";

export function App() {
  const { me, checked } = useAuth();
  if (!checked) return null;
  if (!me) return <LoginPage />;
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<ExceptionsPage />} />
        <Route path="cases/:id" element={<CasePage />} />
        <Route path="position" element={<PositionPage />} />
        <Route path="stress" element={<StressPage />} />
        <Route path="value" element={<ValuePage />} />
        <Route path="feeds" element={<FeedsPage />} />
        <Route path="learning" element={<LearningPage />} />
        <Route path="checks" element={<ChecksPage />} />
        <Route path="proof" element={<ProofPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
