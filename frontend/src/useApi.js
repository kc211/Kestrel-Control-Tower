import { useEffect, useState } from "react";

export default function useApi(url) {
  const [state, setState] = useState({});
  useEffect(() => {
    let ignore = false; // drop replies for filters that are no longer selected
    fetch(url)
      .then((res) => {
        if (!res.ok) throw new Error(`Request failed (${res.status})`);
        return res.json();
      })
      .then((data) => !ignore && setState({ url, data }))
      .catch((err) => !ignore && setState({ url, error: err.message }));
    return () => { ignore = true; };
  }, [url]);
  return state.url === url ? state : {}; // never show old data under new filters
}