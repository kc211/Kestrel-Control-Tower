import useApi from "./useApi.js";

const inr = (v) => `₹${v.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
const num = (v) => v.toLocaleString("en-IN");
const pct = (v) => (v === null ? "–" : v.toFixed(2));

function Table({ title, headers, rows }) {
  return (
    <section className="mt-6">
      <h3 className="mb-2 font-semibold">{title}</h3>
      {rows.length === 0 ? <p>No data for this selection.</p> : (
        <div className="overflow-x-auto rounded-lg bg-white shadow-sm">
          <table className="w-full text-sm">
            <thead className="text-slate-500">
              <tr className="border-b border-slate-200">
                {headers.map((h) => <th className="p-2 text-left" key={h}>{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((cells, i) => (
                <tr className="border-b border-slate-100" key={i}>
                  {cells.map((c, j) => <td className="p-2" key={j}>{c}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function ColdChain({ filters }) {
  const { data, error } = useApi(`/api/coldchain?${filters}`);
  if (error) return <p className="mt-4 text-red-700">{error}. Check that the backend is running.</p>;
  if (!data) return <p className="mt-4">Loading…</p>;
  const { excursions, returns, stock, warehouses, monthly } = data;

  const cards = [
    ["Excursions per 100 chilled deliveries", pct(excursions.per_100),
      `${num(excursions.excursions)} of ${num(excursions.chilled_deliveries)}`],
    ["Cold chain returns, approved", inr(returns.approved_inr),
      `${inr(returns.approved_non_chilled_inr)} is on non-chilled products`],
    ["Cold chain returns, pending", inr(returns.pending_inr), "Not yet approved"],
    ["Near-expiry chilled cases", num(stock.near_expiry_cases),
      `0–7 days left; expired: ${num(stock.expired_cases)}`],
  ];

  return (
    <>
      <p className="mt-4 text-sm text-slate-500">
        Deliveries and returns: {data.start} to {data.end}. Stock: weekly snapshot
        of {stock.snapshot_date ?? "n/a"}, not affected by the period filter.
      </p>
      <div className="mt-2 grid grid-cols-1 gap-3 md:grid-cols-4">
        {cards.map(([label, value, note]) => (
          <div className="rounded-lg bg-white p-3 shadow-sm" key={label}>
            <p className="text-sm text-slate-500">{label}</p>
            <p className="text-2xl font-bold">{value}</p>
            <p className="text-xs text-slate-500">{note}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 rounded-md bg-amber-50 p-3 text-sm text-amber-800">
        Data warning: across all dates, 592 of 783 cold chain return rows are for non-chilled
        products, and excursion rates are similar for chilled (3.12%) and non-chilled (2.95%)
        deliveries. Confirm the source data before acting on these figures.
      </p>

      <Table title="Warehouses by excursion rate"
        headers={["Warehouse", "Chilled deliveries", "Excursions", "Per 100"]}
        rows={warehouses.map((w) =>
          [w.warehouse_name, w.chilled_deliveries, w.excursions, pct(w.per_100)])} />
      <Table title="Near-expiry batches (up to 10, soonest first)"
        headers={["Warehouse", "SKU", "Product", "Batch", "Expiry", "Days left", "Cases"]}
        rows={stock.batches.map((b) => [b.warehouse_name, b.sku_code, b.product_name,
          b.batch_id, b.expiry_date, b.days_left, b.on_hand_cases])} />
      <Table title="Monthly excursions (full history)"
        headers={["Month", "Chilled deliveries", "Excursions", "Per 100"]}
        rows={[...monthly].reverse().map((m) =>
          [m.month, m.chilled_deliveries, m.excursions, pct(m.per_100)])} />
    </>
  );
}