import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { api, useApi } from '@/hooks/useApi';
import { act } from '@/hooks/useSubmit';
import type { BilanPresences } from '@/types';
import { saveText } from '@/utils/fichier';

export type Periode = 'saison' | '30j';

export function usePresences(periode: Periode, groupeId: number | null) {
  const query = `?periode=${periode}${groupeId ? `&groupe_id=${groupeId}` : ''}`;
  const { data, isReady, err, run } = useApi<BilanPresences | null>(`/stats/presences${query}`, null);
  const [isExport, setExport] = useState(false);

  useFocusEffect(
    useCallback(() => {
      run(true);
    }, [run]),
  );

  // Bureau only: one line per player, without any absence reason.
  const exportCsv = async () => {
    setExport(true);
    await act(async () => {
      const csv = await api.text(`/stats/presences.csv${query}`);
      return saveText(`presences-${data?.du ?? ''}-${data?.au ?? ''}.csv`, csv);
    }, 'Export impossible');
    setExport(false);
  };

  return { b: data, isReady, err, reload: run, exportCsv, isExport };
}
