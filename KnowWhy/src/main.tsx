import Live from "./Live";
import { createRoot } from "react-dom/client";
import App from "./App";

declare const __KNOWWHY_RESET_ID__: string;
const resetKey = "knowwhy:reset";
if (
  __KNOWWHY_RESET_ID__ &&
  sessionStorage.getItem(resetKey) !== __KNOWWHY_RESET_ID__
) {
  for (const key of Object.keys(sessionStorage)) {
    if (
      key === "knowwhy:live:job" ||
      key === "knowwhy:simulated-releases:v1" ||
      key === "traceshark:detection" ||
      key.startsWith("traceshark:rca:v1:")
    )
      sessionStorage.removeItem(key);
  }
  sessionStorage.setItem(resetKey, __KNOWWHY_RESET_ID__);
}

createRoot(document.getElementById("root")!).render(
  location.pathname === "/live" ? <Live /> : <App />,
);
