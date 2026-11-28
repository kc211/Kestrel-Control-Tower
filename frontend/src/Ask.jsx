import { useState } from "react";
import useApi from "./useApi.js";

function Result({ url, onExample }) {
  const { data, error } = useApi(url);
  if (error) return <p className="mt-4 text-red-700">{error}</p>;
  if (!data) return <p className="mt-4">Loading…</p>;
  return (
    <div className="mt-4">
      <p className={`rounded-lg p-3 ${data.ok ? "bg-white" : "bg-amber-50 text-amber-800"}`}>
        {data.answer}
      </p>
      {data.examples.map((q) => (
        <button key={q} onClick={() => onExample(q)}
          className="mt-2 block text-left text-sm text-blue-700 underline">{q}</button>
      ))}
      {data.tables.map((t) => (
        <section className="mt-4" key={t.title}>
          <h3 className="mb-2 font-semibold">{t.title}</h3>
          <div className="overflow-x-auto rounded-lg bg-white shadow-sm">
            <table className="w-full text-sm">
              <thead className="text-slate-500">
                <tr>{t.columns.map((c) => <th className="p-2 text-left" key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {t.rows.map((row, i) => (
                  <tr className="border-t border-slate-100" key={i}>
                    {row.map((v, j) => <td className="p-2" key={j}>{v ?? "–"}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      {data.notes.map((n) => <p className="mt-2 text-sm text-slate-500" key={n}>{n}</p>)}
    </div>
  );
}

export default function Ask({ region }) {
  const [text, setText] = useState("");
  const [question, setQuestion] = useState("");

  function submit(q) {
    setText(q);
    setQuestion(q.trim());
  }

  const url = `/api/ask?q=${encodeURIComponent(question)}`
    + (region ? `&region_id=${region}` : "");

  return (
    <section className="mt-4">
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); submit(text); }}>
        <input value={text} onChange={(e) => setText(e.target.value)} maxLength={300}
          aria-label="Question" placeholder="Why did fill rate drop in the West last week?"
          className="flex-1 rounded-md border border-slate-300 bg-white p-2" />
        <button className="rounded-md bg-slate-900 px-4 py-2 text-white">Ask</button>
      </form>
      <p className="mt-1 text-sm text-slate-500">
        Supports a limited set of service and cold chain questions. Put the period in your
        question; the Period dropdown is not used here.
      </p>
      {question.length >= 3 && <Result url={url} onExample={submit} />}
    </section>
  );
}