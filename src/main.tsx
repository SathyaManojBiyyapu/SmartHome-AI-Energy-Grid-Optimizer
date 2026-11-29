import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./style.css";

import { BrowserRouter, Route, Routes } from "react-router-dom";
import CapstoneApp from "./capstone/CapstoneApp";
import AuthGate from "./capstone/AuthGate";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        {/* Main app: Smart Home AI Energy Grid Analyzer (capstone) */}
        <Route path="/mvp/*" element={<App />} />
        <Route path="/*" element={<AuthGate />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
