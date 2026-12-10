// The pages of the app, grouped for the navigation.

export interface PageDef {
  slug: string;
  title: string;
}

export const GROUPS: { name: string; pages: PageDef[] }[] = [
  {
    name: "Sales",
    pages: [
      { slug: "overview", title: "Overview" },
      { slug: "products", title: "Products" },
      { slug: "geography", title: "Geography" },
      { slug: "trends", title: "Trends" },
      { slug: "season-climate", title: "Season & climate" },
      { slug: "lifecycle", title: "Lifecycle" },
      { slug: "most-least-ordered", title: "Most & least ordered" },
      { slug: "demand-calendar", title: "Demand calendar" },
    ],
  },
  {
    name: "Forecasting",
    pages: [
      { slug: "forecast", title: "Forecast & suggestions" },
      { slug: "future-years", title: "Future years (ML)" },
    ],
  },
  {
    name: "Operations",
    pages: [
      { slug: "fabric", title: "Fabric consumption" },
      { slug: "outsourced-stock", title: "Outsourced stock" },
      { slug: "sku-mapping", title: "SKU mapping" },
    ],
  },
  {
    name: "AI",
    pages: [
      { slug: "ai-suggestions", title: "AI suggestions" },
      { slug: "ai-analyst", title: "AI analyst" },
    ],
  },
  {
    name: "Reports & data",
    pages: [
      { slug: "monthly-reports", title: "Monthly reports" },
      { slug: "data", title: "Data" },
    ],
  },
];

export const PAGES: PageDef[] = GROUPS.flatMap((g) => g.pages);
