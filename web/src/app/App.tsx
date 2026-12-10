import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from "react";
import { createBrowserRouter, Navigate, RouterProvider, useRouteError, useSearchParams } from "react-router-dom";
import { Spinner } from "../components/States";
import { Layout } from "./Layout";
import { PAGES } from "./routes";
import { AuthGate } from "./AuthGate";
import { StatusGate } from "./StatusGate";

// One lazy-loaded chunk per page.
const PAGE_VIEWS: Record<string, LazyExoticComponent<ComponentType>> = {
  overview: lazy(() => import("../pages/Overview")),
  products: lazy(() => import("../pages/Products")),
  geography: lazy(() => import("../pages/Geography")),
  trends: lazy(() => import("../pages/Trends")),
  "season-climate": lazy(() => import("../pages/Climate")),
  lifecycle: lazy(() => import("../pages/Lifecycle")),
  "most-least-ordered": lazy(() => import("../pages/Ranking")),
  "demand-calendar": lazy(() => import("../pages/Calendar")),
  forecast: lazy(() => import("../pages/Forecast")),
  "future-years": lazy(() => import("../pages/FutureYears")),
  fabric: lazy(() => import("../pages/Fabric")),
  "outsourced-stock": lazy(() => import("../pages/Outsource")),
  "sku-mapping": lazy(() => import("../pages/SkuMapping")),
  "monthly-reports": lazy(() => import("../pages/Monthly")),
  "ai-suggestions": lazy(() => import("../pages/AiSuggestions")),
  "ai-analyst": lazy(() => import("../pages/Analyst")),
  data: lazy(() => import("../pages/DataPage")),
};

/** Old links of the form ?page=Geography&tab=... (bookmarks from the earlier dashboard) open the matching page. */
function Home() {
  const [sp] = useSearchParams();
  const wanted = PAGES.find((p) => p.title === sp.get("page"));
  const rest = new URLSearchParams(sp);
  rest.delete("page");
  rest.delete("view");
  const q = rest.toString();
  return <Navigate to={`/${wanted?.slug ?? "overview"}${q ? `?${q}` : ""}`} replace />;
}

/** A page that failed to draw shows this instead of a blank screen; the rest of the app keeps working. */
function PageError() {
  const err = useRouteError();
  console.error(err);
  return (
    <div className="rounded-xl border border-line bg-panel p-5 text-[0.9rem]">
      <div className="font-semibold">This page could not be shown.</div>
      <div className="mt-1 text-ink-2">Reload the page to try again. If it happens again, the details are in the browser console.</div>
    </div>
  );
}

const router = createBrowserRouter([
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      ...PAGES.map((p) => {
        const Page = PAGE_VIEWS[p.slug];
        return {
          path: p.slug,
          errorElement: <PageError />,
          element: (
            <Suspense fallback={<Spinner />}>
              <Page />
            </Suspense>
          ),
        };
      }),
      { path: "*", element: <Navigate to="/overview" replace /> },
    ],
  },
]);

export function App() {
  return (
    <AuthGate>
      <StatusGate>
        <RouterProvider router={router} />
      </StatusGate>
    </AuthGate>
  );
}

