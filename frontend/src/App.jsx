import { useState } from "react";
import ColdChain from "./ColdChain.jsx";
import useApi from "./useApi.js";
import Ask from "./Ask.jsx";

const METRICS = [
  ["case_fill_pct", "Fill rate (cases)"],
  ["each_fill_pct", "Fill rate (eaches)"],
  ["otif_pct", "OTIF"],
  ["on_time_pct", "On time"],
  ["late_2h_pct", "Over 2h late"],
];
const PERIODS = {
  q1: "Q1 (Apr–Jun)",
  last_quarter: "Last complete quarter",
  last_month: "Last month",
  last_week: "Last 7 days",
  prior_week: "Previous 7 days",
};
const GROUPS = { outlet: "Outlets", route: "Routes", warehouse: "Warehouses", region: "Regions" };

function Select({ label, value, onChange, options }) {
  return (
    <label className="flex flex-col gap-1 text-sm text-slate-600">
      {label}
      <select
        className="min-w-44 rounded-md border border-slate-300 bg-white p-2 text-slate-900"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  );
}

export default function App() {
  // ?region=1 lets a regional manager bookmark their view (a filter, not access control)
  const [region, setRegion] = useState(
    new URLSearchParams(window.location.search).get("region") || "");
  const [period, setPeriod] = useState("q1");
  const [group, setGroup] = useState("outlet");
  const [sort, setSort] = useState("case_fill_pct");
  const [tab, setTab] = useState("service");
  
  const filters = `period=${period}` + (region ? `&region_id=${region}` : "");
  const meta = useApi("/api/meta");
  const total = useApi(`/api/service?${filters}`);
  const worst = useApi(`/api/service?${filters}&group=${group}&sort=${sort}&limit=10`);

  function changeRegion(value) {
    setRegion(value);
    window.history.replaceState(null, "", value ? `?region=${value}` : window.location.pathname);
  }

  const error = meta.error || total.error || worst.error;
  const summary = total.data?.rows[0];

   return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <main className="mx-auto max-w-6xl p-4">
                <h1 className="text-2xl font-bold">Kestrel Control Tower</h1>
        <div className="mt-3 flex gap-2">
          {[["service", "Service"], ["cold", "Cold chain"],["ask", "Ask"]].map(([id, text]) => (
            <button key={id} onClick={() => setTab(id)}
              className={`rounded-md px-4 py-2 text-sm font-medium ${
                tab === id ? "bg-slate-900 text-white" : "bg-white text-slate-600"}`}>
              {text}
            </button>
          ))}
        </div>
        <p className="text-sm text-slate-500">
          Data up to {meta.data?.anchor_date ?? "…"}. "Last" periods count back from this date.
        </p>

        <div className="mt-4 flex flex-wrap gap-4">
          <Select label="Region" value={region} onChange={changeRegion}
            options={[["", "All regions"],
              ...(meta.data?.regions ?? []).map((r) => [String(r.region_id), r.region_name])]} />
          <Select label="Period" value={period} onChange={setPeriod}
            options={Object.entries(PERIODS)} />
        </div>
                {tab === "cold" && <ColdChain filters={filters} />}
                {tab === "ask" && <Ask region={region} />}
        {tab === "service" && (
          <>
        {error && (
          <p className="mt-4 text-red-700">{error}. Check that the backend is running.</p>
        )}

        <h2 className="mt-6 mb-2 text-lg font-semibold">
          {PERIODS[period]}
          {total.data && (
            <span className="ml-2 text-sm font-normal text-slate-500">
              {total.data.start} to {total.data.end}
            </span>
          )}
        </h2>
        {!total.data && !total.error && <p>Loading…</p>}
        {total.data && !summary && <p>No delivered orders for this selection.</p>}
        {summary && (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {METRICS.map(([key, label]) => (
              <div className="rounded-lg bg-white p-3 shadow-sm" key={key}>
                <p className="text-sm text-slate-500">{label}</p>
                <p className="text-2xl font-bold">{summary[key].toFixed(2)}%</p>
              </div>
            ))}
          </div>
        )}

        <h2 className="mt-6 mb-2 text-lg font-semibold">Worst 10</h2>
        <div className="mb-3 flex flex-wrap gap-4">
          <Select label="Show" value={group} onChange={setGroup}
            options={Object.entries(GROUPS)} />
          <Select label="Rank by" value={sort} onChange={setSort} options={METRICS} />
        </div>
        {!worst.data && !worst.error && <p>Loading…</p>}
        {worst.data && (
          <div className="overflow-x-auto rounded-lg bg-white shadow-sm">
            <table className="w-full text-sm">
              <thead className="text-slate-500">
                <tr className="border-b border-slate-200">
                  <th className="p-2 text-left">Name</th>
                  <th className="p-2 text-right">Orders</th>
                  {METRICS.map(([key, label]) => (
                    <th className="p-2 text-right" key={key}>{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {worst.data.rows.map((row) => (
                  <tr className="border-b border-slate-100" key={row.id}>
                    <td className="p-2">{row.name}</td>
                    <td className="p-2 text-right">
                      {row.orders}
                      {row.orders < 10 && (
                        <span className="ml-1 text-xs text-amber-700">low sample</span>
                      )}
                    </td>
                    {METRICS.map(([key]) => (
                      <td key={key}
                        className={`p-2 text-right ${key === sort ? "bg-amber-50 font-semibold" : ""}`}>
                        {row[key].toFixed(2)}%
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p className="mt-4 text-sm text-slate-500">
          Delivered and partial orders only; test outlets excluded. On time: delay of 30 minutes
          or less. In full: at least 90% of eaches (our assumption). OTIF: both.
          Outlet rankings include only active outlets.
        </p>
                  </>
        )}
      </main>
    </div>
  );
}