import { useCallback, useState } from 'react';
import { errMsg } from '@/hooks/useApi';
import { hap } from '@/utils/hap';

export function useSubmit() {
  const [isLoad, setLoad] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = useCallback(async (fn: () => Promise<string | void>) => {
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
      setLoad(false);
    }
  }, []);

  return { isLoad, err, setErr, run };
}
