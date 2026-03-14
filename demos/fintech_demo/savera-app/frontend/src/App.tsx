import { Routes, Route, Navigate } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import Overview from "./pages/Overview";
import Personalization from "./pages/Personalization";
import Risk from "./pages/Risk";
import KycAml from "./pages/KycAml";
import Intelligence from "./pages/Intelligence";
import { useTheme } from "./hooks/useTheme";

function App() {
  const { theme, toggleTheme } = useTheme();

  return (
    <div className="flex h-screen overflow-hidden bg-savera-bg">
      <Sidebar theme={theme} onToggleTheme={toggleTheme} />
      <main className="flex-1 overflow-y-auto ml-60">
        <div className="p-8 max-w-[1600px] mx-auto">
          <Routes>
            <Route path="/" element={<Navigate to="/overview" replace />} />
            <Route path="/overview" element={<Overview />} />
            <Route path="/personalization" element={<Personalization />} />
            <Route path="/risk" element={<Risk />} />
            <Route path="/kyc-aml" element={<KycAml />} />
            <Route path="/ai-agents" element={<Intelligence />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

export default App;
