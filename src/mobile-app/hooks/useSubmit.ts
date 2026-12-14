import { useCallback, useRef, useState } from 'react';
import { errMsg } from '@/hooks/useApi';
import { tell } from '@/utils/ask';
import { hap } from '@/utils/hap';

// One-shot action: haptic feedback, error shown in a dialog; null on failure.
export async function act<T>(job: () => Promise<T>, title: string): Promise<T | null> {
  try {
    const r = await job();
    hap.ok();
    return r ?? ({} as T);
  } catch (e) {
    hap.err();
    tell(title, errMsg(e));
    return null;
  }
}

export function useSubmit() {
  const [isLoad, setLoad] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  // A run asked while another is under way (Enter key during a retried login) is ignored.
  const busy = useRef(false);

  const run = useCallback(async (fn: () => Promise<string | void>) => {
    if (busy.current) return false;
    busy.current = true;
    setLoad(true);
    setErr(null);
    try {
      const msg = await fn();
      if (msg) {
        hap.err();
        setErr(msg);
        return false;
      }
      hap.ok();
      return true;
    } catch (e) {
      hap.err();
      setErr(errMsg(e));
      return false;
    } finally {
      busy.current = false;
      setLoad(false);
    }
  }, []);

  return { isLoad, err, setErr, run };
}
