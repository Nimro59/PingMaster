import { useEffect, useRef, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Loader } from '@/components/ui/Empty';
import { Notice } from '@/components/ui/Notice';
import { Sheet } from '@/components/ui/Sheet';
import { gs, sp, txt } from '@/constants/theme';
import { champApi, phaseLabel } from '@/hooks/useEquipes';
import type { SyncFFTT, SyncLigne } from '@/types';
import { ddmm, plural } from '@/utils/fmt';

type Props = { visible: boolean; onDone: () => void; onClose: () => void };

const ligne = (l: SyncLigne) =>
  `${l.equipe} · J${l.journee} · ${ddmm(l.date)}${l.heure ? ` ${l.heure}` : ''} · ${l.domicile ? 'contre' : 'à'} ${l.adversaire}`;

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
              <Text style={txt.body}>{plural(res.equipes.length, 'équipe')}</Text>
              {res.equipes.map(e => (
                <View key={`${e.championnat}-${e.equipe}-${e.phase}`} style={[gs.row, s.eq]}>
                  <Text style={[txt.sub, txt.num, gs.fill]} numberOfLines={1}>
                    {e.equipe} · {phaseLabel(e.phase)} · {e.division}
                    {e.poule ? ` poule ${e.poule}` : ''}
                  </Text>
                  {e.nouvelle && <Badge label="Nouvelle" tone="success" />}
                  {e.modifiee && <Badge label="Division" tone="live" />}
                </View>
              ))}
            </Card>
          )}
          <Card style={s.sum}>
            <Text style={[txt.body, txt.num]}>
              {plural(res.nouvelles.length, 'nouvelle rencontre', 'nouvelles rencontres')} ·{' '}
              {plural(res.modifiees.length, 'modifiée', 'modifiées')} · {plural(res.inchangees, 'inchangée', 'inchangées')}
            </Text>
            {[...res.nouvelles, ...res.modifiees].slice(0, 40).map((l, i) => (
              <Text key={`${l.equipe}-${l.journee}-${i}`} style={[txt.sub, txt.num]} numberOfLines={1}>
                {ligne(l)}
              </Text>
            ))}
          </Card>
          {!!res.autres.length && (
            <Notice
              tone="muted"
              icon="information-circle-outline"
              text={`Hors championnat, visibles dans les pages publiques : ${res.autres.join(', ')}.`}
            />
          )}
          {!!res.ecartees.length && (
            <Notice tone="muted" icon="information-circle-outline" text={`Écartées (calendrier hors de la saison en cours) : ${res.ecartees.join(', ')}.`} />
          )}
          <Btn
            label={changes ? `Appliquer (${changes})` : 'Déjà à jour'}
            icon="checkmark"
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
