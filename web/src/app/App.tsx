import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from "react";
import { createBrowserRouter, Navigate, RouterProvider, useSearchParams } from "react-router-dom";
import { Spinner } from "../components/States";
import { NotYetMigrated } from "../pages/NotYetMigrated";
import { Layout } from "./Layout";
import { PAGES } from "./routes";
import { StatusGate } from "./StatusGate";

// Migrated pages are registered here (one lazy-loaded chunk each); every other page shows where to find it meanwhile.
const MIGRATED: Record<string, LazyExoticComponent<ComponentType>> = {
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
  "monthly-reports": lazy(() => import("../pages/Monthly")),
  data: lazy(() => import("../pages/DataPage")),
};

/** Old Streamlit links (?page=Geography&tab=...) open the matching page. */
function Home() {
  const [sp] = useSearchParams();
  const wanted = PAGES.find((p) => p.streamlit === sp.get("page"));
  const rest = new URLSearchParams(sp);
  rest.delete("page");
  rest.delete("view");
  const q = rest.toString();
  return <Navigate to={`/${wanted?.slug ?? "overview"}${q ? `?${q}` : ""}`} replace />;
}

const router = createBrowserRouter([
  {
    path: "/",
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      ...PAGES.map((p) => {
        const Page = MIGRATED[p.slug];
        return {
          path: p.slug,
          element: Page ? (
            <Suspense fallback={<Spinner />}>
              <Page />
            </Suspense>
          ) : (
            <NotYetMigrated page={p} />
          ),
        };
      }),
      { path: "*", element: <Navigate to="/overview" replace /> },
    ],
  },
]);

export function App() {
  return (
    <StatusGate>
      <RouterProvider router={router} />
    </StatusGate>
  );
}

