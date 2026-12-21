import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { phaseLabel, useBrulage } from '@/hooks/useEquipes';
import { useRefresh } from '@/hooks/useStats';
import type { Brulage, BrulageJoueur, Championnat, PhaseRef } from '@/types';
import { ptsLabel } from '@/utils/fmt';

const CHAMPS: { key: Championnat; title: string }[] = [
  { key: 'masculin', title: 'Championnat' },
  { key: 'feminin', title: 'Championnat féminin' },
];

// Captains and bureau: who played in which team at each journée, and the team where each player is burnt.
export default function BrulageScreen() {
  const [sel, setSel] = useState<PhaseRef | null>(null);
  const { b, isLoad, isReady, err, reload } = useBrulage(sel?.saison, sel?.phase);
  const { isRefresh, refresh } = useRefresh(() => reload(true));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={b ? `Saison ${b.saison}` : 'Championnat'} title="Brûlage">
        {!!b && (
          <Segmented
            opts={[1, 2].map(p => ({ key: String(p), label: phaseLabel(p) }))}
            value={String(sel?.phase ?? b.phase)}
            onChange={k => setSel({ saison: b.saison, phase: Number(k) })}
          />
        )}
      </Header>
      {b ? (
        <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false} refreshControl={pull(isRefresh, refresh)}>
          <Body b={b} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={() => reload()} empty={null} />
      )}
    </Screen>
  );
}

function Body({ b }: { b: Brulage }) {
  if (!b.joueurs.length) {
    return <Empty icon="flame-outline" title="Aucun joueur aligné" sub="Le tableau se remplit avec les compositions et les feuilles de match." />;
  }
  return (
    <>
      <Text style={[txt.sub, txt.para]}>
        {b.seuil
          ? `À partir de ${b.seuil} rencontres dans la phase, un joueur est brûlé : il ne joue plus dans une équipe de numéro supérieur à celui affiché.`
          : 'Règle du brûlage désactivée : le tableau montre seulement qui a joué où.'}{' '}
        Feuilles officielles de la FFTT d’abord, compositions de l’app sinon ; en pointillés, les compositions publiées à venir.
      </Text>
      {CHAMPS.map(({ key, title }) => {
        const list = b.joueurs.filter(j => j.championnat === key);
        return (
          !!list.length && (
            <Section key={key} title={`${title} · ${list.length}`}>
              {list.map(j => (
                <Joueur key={j.joueur_id} j={j} />
              ))}
            </Section>
          )
        );
      })}
    </>
  );
}

function Joueur({ j }: { j: BrulageJoueur }) {
  const name = `${j.prenom} ${j.nom}`;
  return (
    <Card pad={sp.md} style={s.card}>
      <View style={[gs.row, s.top]}>
        <Avatar name={name} size={36} />
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {name}
          </Text>
          <Text style={[txt.sub, txt.num]}>
            {[ptsLabel(j.points, true), j.equipe ? `effectif de l’équipe ${j.equipe}` : null].filter(Boolean).join(' · ')}
          </Text>
        </View>
        {j.brule_en ? (
          <Badge label={`Brûlé en ${j.brule_en}`} tone="live" icon="flame-outline" />
        ) : (
          <Badge label="Libre" tone="muted" />
        )}
      </View>
      <View style={[gs.row, s.matchs]}>
        {j.matchs.map(m => (
          <View key={`${m.journee}-${m.numero}`} style={[s.match, m.prevu && s.prevu]}>
            <Text style={[txt.sub, txt.num]}>
              J{m.journee} · équipe {m.numero}
            </Text>
          </View>
        ))}
      </View>
    </Card>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  card: { gap: sp.md },
  top: { gap: sp.md },
  matchs: { gap: sp.xs, flexWrap: 'wrap' },
  match: { paddingHorizontal: sp.sm, paddingVertical: sp.xs, borderRadius: rad.sm, borderWidth: 1, borderColor: C.bgElevated, backgroundColor: C.bgElevated },
  prevu: { borderStyle: 'dashed', borderColor: C.textMuted, backgroundColor: 'transparent' },
});
