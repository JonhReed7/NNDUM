import { useEffect, useState } from 'react';
import { getAnalysis } from '../services/api.js';

export function useAnalysisResult(id, refresh) {
  const [state, setState] = useState(null);

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    let timer;

    async function read() {
      try {
        const result = await getAnalysis(id, controller.signal);
        if (controller.signal.aborted) return;
        setState({ id, result });
        if (result.status === 'pending' || result.status === 'in_progress') {
          timer = window.setTimeout(read, 2000);
        }
      } catch (error) {
        if (!controller.signal.aborted) setState({ id, error: error.message });
      }
    }

    read();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [id, refresh]);

  return state?.id === id ? state : {};
}
