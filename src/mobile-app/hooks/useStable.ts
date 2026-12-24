import { useCallback, useLayoutEffect, useRef } from 'react';

// Always runs the latest function, under an identity that never changes: a long list given it is not drawn again.
export function useStable<A extends unknown[], R>(fn: (...args: A) => R) {
  const ref = useRef(fn);
  useLayoutEffect(() => {
    ref.current = fn;
  });
  return useCallback((...args: A) => ref.current(...args), []);
}
