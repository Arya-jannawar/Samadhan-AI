import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { LocaleProvider } from "./i18n";
import { cache, session } from "./api";
import App from "./App";
import "./style.css";
import "../../../packages/ui/signin.css";
import { initTheme } from "../../../packages/ui/theme";
initTheme();
void session.restore().then(() => createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={cache}>
      <LocaleProvider>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </LocaleProvider>
    </QueryClientProvider>
  </StrictMode>,
));
