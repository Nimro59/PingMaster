import { useNavigation, usePreventRemove } from '@react-navigation/native';
import { useRef } from 'react';
import { ask } from '@/utils/ask';

// Unsaved work: asked before the screen is left. The function returned opens the way, once it is saved.
export function useSortie(isDirty: boolean) {
  const nav = useNavigation();
  const isFree = useRef(false);
  usePreventRemove(isDirty, async ({ data }) => {
    if (isFree.current || (await ask('Quitter sans enregistrer ?', 'Tes changements seront perdus.', 'Quitter', true))) {
      nav.dispatch(data.action);
    }
  });
  return () => {
    isFree.current = true;
  };
}
