import { useState, useEffect, useCallback, useRef } from 'react';
import { checkHealth } from '../services/api';
const INITIAL_POLL_DELAY_MS = 1_000;
const MAX_POLL_DELAY_MS = 15_000;
export function useHealth() {
  const [state, setState] = useState({
    healthy: null,
    modelsLoaded: null,
    dymn10Available: false,
    checking: true
  });
  const activeRequestRef = useRef(null);
  const retryTimerRef = useRef(null);
  const pollAttemptRef = useRef(0);
  const mountedRef = useRef(false);
  const check = useCallback(async () => {
    window.clearTimeout(retryTimerRef.current);
    retryTimerRef.current = null;
    activeRequestRef.current?.abort();
    const controller = new AbortController();
    activeRequestRef.current = controller;
    setState(s => ({
      ...s,
      checking: true
    }));
    try {
      const data = await checkHealth({
        signal: controller.signal
      });
      if (controller.signal.aborted || !mountedRef.current) return;
      const healthy = data.status === 'ok';
      const modelsLoaded = data.models_loaded === true;
      setState({
        healthy,
        modelsLoaded,
        dymn10Available: data.dymn10?.enabled === true && data.dymn10?.available === true,
        checking: false
      });
      if (healthy && !modelsLoaded) {
        const delay = Math.min(INITIAL_POLL_DELAY_MS * 2 ** pollAttemptRef.current, MAX_POLL_DELAY_MS);
        pollAttemptRef.current += 1;
        retryTimerRef.current = window.setTimeout(check, delay);
      } else {
        pollAttemptRef.current = 0;
      }
    } catch {
      if (controller.signal.aborted || !mountedRef.current) return;
      pollAttemptRef.current = 0;
      setState({
        healthy: false,
        modelsLoaded: false,
        dymn10Available: false,
        checking: false
      });
    } finally {
      if (activeRequestRef.current === controller) activeRequestRef.current = null;
    }
  }, []);
  useEffect(() => {
    mountedRef.current = true;
    check();
    return () => {
      mountedRef.current = false;
      window.clearTimeout(retryTimerRef.current);
      activeRequestRef.current?.abort();
    };
  }, [check]);
  return {
    ...state,
    retry: check
  };
}
