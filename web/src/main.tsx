import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./app/App";
import { ApiError } from "./api/client";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,                       // the data changes only on ingest; results stay fresh while browsing
      gcTime: 10 * 60_000,
      refetchOnWindowFocus: false,
      // retry while the backend is still loading the data (503); do not retry real errors
      retry: (n, err) => err instanceof ApiError && err.status === 503 && n < 20,
      retryDelay: 1500,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
