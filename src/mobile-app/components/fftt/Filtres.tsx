import { useMemo, useState } from 'react';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Segmented } from '@/components/ui/Segmented';
import type { EquipeBilan } from '@/types';

export const nomBilan = (e: EquipeBilan) => (e.championnat === 'feminin' && !/ F$/.test(e.libelle) ? `${e.libelle} F` : e.libelle);

// Phase and team of a review read from the match sheets. cles: the FFTT teams that stay in.
export function useFiltres(equipes: EquipeBilan[]) {
  const [phase, setPhase] = useState('0');
  const [nom, setNom] = useState<string | null>(null);
  const cles = useMemo(
    () => new Set(equipes.filter(e => (phase === '0' || e.phase === Number(phase)) && (!nom || nomBilan(e) === nom)).map(e => e.cle)),
    [equipes, phase, nom],
  );
  return { equipes, cles, phase, setPhase, nom, setNom };
}

export function Filtres({ f: { equipes, phase, setPhase, nom, setNom } }: { f: ReturnType<typeof useFiltres> }) {
  const noms = [...new Set(equipes.map(nomBilan))];
  return (
    <>
      {new Set(equipes.map(e => e.phase)).size > 1 && (
        <Segmented
          opts={[
            { key: '0', label: 'Saison' },
            { key: '1', label: 'Phase 1' },
            { key: '2', label: 'Phase 2' },
          ]}
          value={phase}
          onChange={setPhase}
        />
      )}
      {noms.length > 1 && (
        <ChipBar>
          <Chip label="Toutes" isDot={false} isOn={!nom} onPress={() => setNom(null)} />
          {noms.map(n => (
            <Chip key={n} label={n} isDot={false} isOn={nom === n} onPress={() => setNom(n)} />
          ))}
        </ChipBar>
      )}
    </>
  );
}
