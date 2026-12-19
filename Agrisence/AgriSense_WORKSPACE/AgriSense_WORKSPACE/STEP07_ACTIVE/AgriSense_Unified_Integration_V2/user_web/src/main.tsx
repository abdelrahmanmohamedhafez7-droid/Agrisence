import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/noto-sans-arabic/400.css";
import "@fontsource/noto-sans-arabic/600.css";
import "./styles/tokens.css";
import "./styles/app.css";
import { I18nProvider } from "./i18n/I18nProvider";
import { PreferencesProvider } from "./state/Preferences";
import { SessionProvider } from "./state/Session";
import { App } from "./App";

const container = document.getElementById("root");
if (!container) throw new Error("the notebook has no mount point");

createRoot(container).render(
  <StrictMode>
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <App />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  </StrictMode>
);
