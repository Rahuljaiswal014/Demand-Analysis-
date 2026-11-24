import type { PageDef } from "../app/routes";
import { STREAMLIT_URL } from "../app/routes";
import { InfoBox } from "../components/States";

/** Shown for pages still to be migrated: the Streamlit version keeps serving them meanwhile. */
export function NotYetMigrated({ page }: { page: PageDef }) {
  return (
    <InfoBox>
      <p className="font-medium">This page is being moved to the new app (migration phase {page.phase}).</p>
      <p className="mt-1">
        Until then it is available in the Streamlit dashboard:{" "}
        <a className="text-accent underline" href={`${STREAMLIT_URL}/?page=${encodeURIComponent(page.streamlit)}`} target="_blank" rel="noreferrer">
          open {page.title} in Streamlit
        </a>{" "}
        (start it with <code>run_dashboard.bat</code> if it is not running).
      </p>
    </InfoBox>
  );
}
