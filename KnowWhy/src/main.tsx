import Live from "./Live";
import { createRoot } from "react-dom/client";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  location.pathname === "/live" ? <Live /> : <App />,
);
