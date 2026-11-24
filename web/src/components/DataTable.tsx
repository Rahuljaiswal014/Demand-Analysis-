import { useMemo, useRef, useState } from "react";
import { type ColumnDef, type SortingState, flexRender, getCoreRowModel, getFilteredRowModel, getSortedRowModel, useReactTable } from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import clsx from "clsx";
import type { Table } from "../api/hooks";
import { formatValue } from "../lib/format";

type Row = unknown[];

/**
 * A server table (columns + rows) as a sortable, searchable, virtualised grid. Values are formatted from the column's
 * type and format hint; sorting uses the raw values, so numbers sort as numbers.
 */
export function DataTable({ table, height = 420, search = false, pinFirst = false, downloadHref, downloadLabel = "Download (CSV)", caption }: {
  table: Table; height?: number; search?: boolean; pinFirst?: boolean; downloadHref?: string; downloadLabel?: string; caption?: string;
}) {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [query, setQuery] = useState("");
  const columns = useMemo<ColumnDef<Row>[]>(
    () =>
      table.columns.map((c, i) => ({
        id: c.key,
        header: c.label,
        accessorFn: (r: Row) => r[i],
        cell: (info) => formatValue(info.getValue(), c.type, c.format),
        sortingFn: c.type === "number" ? "basic" : "alphanumeric",
        sortUndefined: "last",
        meta: { type: c.type },
      })),
    [table.columns],
  );
  const t = useReactTable({
    data: table.rows,
    columns,
    state: { sorting, globalFilter: query },
    onSortingChange: setSorting,
    onGlobalFilterChange: setQuery,
    globalFilterFn: (row, _id, value: string) =>
      row.original.some((v) => v !== null && v !== undefined && String(v).toLowerCase().includes(value.toLowerCase())),
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });
  const rows = t.getRowModel().rows;
  const scrollRef = useRef<HTMLDivElement>(null);
  const virtual = useVirtualizer({ count: rows.length, getScrollElement: () => scrollRef.current, estimateSize: () => 33, overscan: 12 });
  const items = virtual.getVirtualItems();
  const padTop = items.length ? items[0].start : 0;
  const padBottom = items.length ? virtual.getTotalSize() - items[items.length - 1].end : 0;
  const autoHeight = Math.min(height, 37 + rows.length * 33 + 4);

  return (
    <div>
      {(search || downloadHref) && (
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          {search ? (
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search this table"
              className="w-64 rounded-md border border-line bg-panel px-2.5 py-1.5 text-[0.85rem] outline-none focus:border-accent"
            />
          ) : <span />}
          {downloadHref && <DownloadLink href={downloadHref} label={downloadLabel} />}
        </div>
      )}
      <div ref={scrollRef} className="overflow-auto rounded-lg border border-line" style={{ height: autoHeight }}>
        <table className="tabular w-full border-collapse text-[0.84rem]">
          <thead className="sticky top-0 z-10 bg-panel-2">
            {t.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h, i) => {
                  const num = (h.column.columnDef.meta as { type?: string })?.type === "number";
                  const dir = h.column.getIsSorted();
                  return (
                    <th
                      key={h.id}
                      onClick={h.column.getToggleSortingHandler()}
                      className={clsx("cursor-pointer border-b border-line px-2.5 py-2 font-medium whitespace-nowrap text-ink-2 select-none",
                        num ? "text-right" : "text-left", pinFirst && i === 0 && "sticky left-0 z-20 bg-panel-2")}
                      aria-sort={dir === "asc" ? "ascending" : dir === "desc" ? "descending" : "none"}
                    >
                      {flexRender(h.column.columnDef.header, h.getContext())}
                      {dir === "asc" ? " ▲" : dir === "desc" ? " ▼" : ""}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody>
            {padTop > 0 && <tr style={{ height: padTop }} />}
            {items.map((vi) => {
              const row = rows[vi.index];
              return (
                <tr key={row.id} className="border-b border-line/70 hover:bg-panel-2">
                  {row.getVisibleCells().map((cell, i) => {
                    const num = (cell.column.columnDef.meta as { type?: string })?.type === "number";
                    return (
                      <td key={cell.id} className={clsx("px-2.5 py-1.5 whitespace-nowrap", num ? "text-right" : "text-left",
                        pinFirst && i === 0 && "sticky left-0 bg-panel font-medium")}>
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
            {padBottom > 0 && <tr style={{ height: padBottom }} />}
            {rows.length === 0 && (
              <tr><td colSpan={table.columns.length} className="px-3 py-4 text-center text-muted">empty</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {(caption || table.total > table.rows.length) && (
        <p className="mt-1 text-[0.78rem] text-muted">
          {table.total > table.rows.length ? `Showing ${table.rows.length.toLocaleString("en-US")} of ${table.total.toLocaleString("en-US")} rows; the download has all of them. ` : ""}
          {caption}
        </p>
      )}
    </div>
  );
}

export function DownloadLink({ href, label }: { href: string; label: string }) {
  return (
    <a href={href} download className="rounded-md border border-line bg-panel px-3 py-1.5 text-[0.82rem] font-medium text-ink hover:border-accent hover:text-accent">
      {label}
    </a>
  );
}
