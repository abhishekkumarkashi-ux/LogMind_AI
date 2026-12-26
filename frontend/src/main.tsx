import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import Session from "./Session";
import "./style.css";

const client = new QueryClient({
  defaultOptions: { queries: { gcTime: 60_000 } },
});
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <Session />
    </BrowserRouter>
  </QueryClientProvider>,
);
