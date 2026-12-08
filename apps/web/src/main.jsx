import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App.jsx";

const CloudApp = import.meta.env.VITE_CLOUD_RUN_API_URL
  ? lazy(() => import("./CloudEntry.jsx"))
  : null;

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Suspense fallback={<p>Loading reconstruction…</p>}>
      {CloudApp ? <CloudApp /> : <App />}
    </Suspense>
  </StrictMode>,
);
