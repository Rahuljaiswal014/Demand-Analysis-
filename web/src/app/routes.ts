// The pages of the Streamlit app (PAGES in app.py), grouped for the navigation. `streamlit` is the page's name there, used
// to link to the Streamlit version until a page is migrated, and to keep old ?page= links working.

export interface PageDef {
  slug: string;
  title: string;
  streamlit: string;
  phase: number;          // migration phase in docs/react-migration-plan.md
}

export const GROUPS: { name: string; pages: PageDef[] }[] = [
  {
    name: "Sales",
    pages: [
      { slug: "overview", title: "Overview", streamlit: "Overview", phase: 1 },
      { slug: "products", title: "Products", streamlit: "Products", phase: 2 },
      { slug: "geography", title: "Geography", streamlit: "Geography", phase: 2 },
      { slug: "trends", title: "Trends", streamlit: "Trends", phase: 2 },
      { slug: "season-climate", title: "Season & climate", streamlit: "Season & climate", phase: 2 },
      { slug: "lifecycle", title: "Lifecycle", streamlit: "Lifecycle", phase: 2 },
      { slug: "most-least-ordered", title: "Most & least ordered", streamlit: "Most & least ordered", phase: 2 },
      { slug: "demand-calendar", title: "Demand calendar", streamlit: "Demand calendar", phase: 2 },
    ],
  },
  {
    name: "Forecasting",
    pages: [
      { slug: "forecast", title: "Forecast & suggestions", streamlit: "Forecast & suggestions", phase: 3 },
      { slug: "future-years", title: "Future years (ML)", streamlit: "Future years (ML)", phase: 3 },
    ],
  },
  {
    name: "Operations",
    pages: [
      { slug: "fabric", title: "Fabric consumption", streamlit: "Fabric consumption", phase: 4 },
      { slug: "outsourced-stock", title: "Outsourced stock", streamlit: "Outsourced stock", phase: 5 },
    ],
  },
  {
    name: "AI",
    pages: [
      { slug: "ai-suggestions", title: "AI suggestions", streamlit: "AI suggestions", phase: 7 },
      { slug: "ai-analyst", title: "AI analyst", streamlit: "AI analyst", phase: 7 },
    ],
  },
  {
    name: "Reports & data",
    pages: [
      { slug: "monthly-reports", title: "Monthly reports", streamlit: "Monthly reports", phase: 6 },
      { slug: "data", title: "Data", streamlit: "Data", phase: 1 },
    ],
  },
];

export const PAGES: PageDef[] = GROUPS.flatMap((g) => g.pages);
export const STREAMLIT_URL = "http://localhost:8501";
