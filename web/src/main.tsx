import "./migrateStorage";
import "@adsk/weave-shadcn/styles";
import "./index.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { initApiSession } from "@/api/client";

async function bootstrap() {
  await initApiSession();
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}

void bootstrap();
