import "./migrateStorage";
import "@adsk/weave-shadcn/styles";
import "./index.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { initApiSession } from "@/api/client";
import SignInGate from "@/components/SignInGate";
import AppThemeProvider from "@/theme/AppThemeProvider";

const root = createRoot(document.getElementById("root")!);

function renderApp() {
  root.render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}

async function bootstrap() {
  const session = await initApiSession();
  if (session.authDisabled || session.authenticated) {
    renderApp();
    return;
  }
  root.render(
    <StrictMode>
      <AppThemeProvider>
        <SignInGate onSignedIn={renderApp} />
      </AppThemeProvider>
    </StrictMode>,
  );
}

void bootstrap();
