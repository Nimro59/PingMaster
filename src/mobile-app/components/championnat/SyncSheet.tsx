import { useEffect, useRef, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Changes } from '@/components/championnat/Changes';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Loader } from '@/components/ui/Empty';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import { champApi, phaseLabel } from '@/hooks/useEquipes';
import type { SyncFFTT } from '@/types';
import { plural } from '@/utils/fmt';

type Props = { visible: boolean; onDone: () => void; onClose: () => void };

// Preview on opening, then the same update is applied; the evening task does it too.
export function SyncSheet({ visible, onDone, onClose }: Props) {
  const [res, setRes] = useState<SyncFFTT | null>(null);
  const [isLoad, setLoad] = useState(false);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    if (!visible) {
      setRes(null);
      return;
    }
    let live = true;
    (async () => {
      const r = await champApi.syncFFTT(true);
      if (!live) return;
      if (r) setRes(r);
      else close.current();
    })();
    return () => {
      live = false;
    };
  }, [visible]);

  const apply = async () => {
    setLoad(true);
    const r = await champApi.syncFFTT(false);
    setLoad(false);
    if (r) {
      onDone();
      onClose();
    }
  };

  const neuves = res?.equipes.filter(e => e.nouvelle || e.modifiee) ?? [];
  const changes = res ? neuves.length + res.nouvelles.length + res.modifiees.length : 0;

  return (
    <Sheet visible={visible} onClose={onClose} title="Mettre à jour depuis la FFTT" sub={res ? `Saison ${res.saison}` : undefined} full>
      {res ? (
        <ScrollView contentContainerStyle={s.body} bounces={false}>
          <Text style={[txt.sub, txt.para]}>
            Équipes du championnat, divisions, poules et calendrier d’après la FFTT. Capitaines, effectifs, compositions et
            résultats saisis restent tels quels. Les convoqués sont prévenus si une date ou une heure change.
          </Text>
          {!!res.equipes.length && (
            <Card style={s.sum}>
              <Text style={txt.h3}>{plural(res.equipes.length, 'équipe')}</Text>
              {res.equipes.map(e => (
                <View key={`${e.championnat}-${e.equipe}-${e.phase}`} style={[gs.row, s.eq]}>
                  <Text style={[txt.sub, txt.num, gs.fill]} numberOfLines={1}>
                    {e.equipe}, {phaseLabel(e.phase).toLowerCase()}, {e.division}
                    {e.poule ? ` poule ${e.poule}` : ''}
                  </Text>
                  {e.nouvelle && <Badge label="Nouvelle" tone="success" />}
                  {e.modifiee && <Badge label="Modifiée" tone="live" />}
                </View>
              ))}
            </Card>
          )}
          <Changes {...res} />
          {!!res.autres.length && (
            <Text style={txt.sub}>Hors championnat, visibles dans les pages publiques : {res.autres.join(', ')}.</Text>
          )}
          {!!res.ecartees.length && (
            <Text style={txt.sub}>Écartées, car leur calendrier est hors de la saison en cours : {res.ecartees.join(', ')}.</Text>
          )}
          <Btn
            label={changes ? `Appliquer (${changes})` : 'Déjà à jour'}
            size="lg"
            isLoad={isLoad}
            disabled={!changes}
            onPress={apply}
          />
        </ScrollView>
      ) : (
        <Loader />
      )}
    </Sheet>
  );
}

const s = StyleSheet.create({
  body: { gap: sp.lg, paddingBottom: sp.xl },
  sum: { gap: sp.xs },
  eq: { gap: sp.sm },
});
