import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Empty } from '@/components/ui/Empty';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { phaseLabel, useBrulage } from '@/hooks/useEquipes';
import { useRefresh } from '@/hooks/useStats';
import type { Brulage, BrulageJoueur, Championnat, PhaseRef } from '@/types';
import { plural } from '@/utils/fmt';

const CHAMPS: { key: Championnat; title: string }[] = [
  { key: 'masculin', title: 'Championnat masculin' },
  { key: 'feminin', title: 'Championnat féminin' },
];

// Captains and bureau: who played in which team at each journée, and the team where each player is burnt.
export default function BrulageScreen() {
  const [sel, setSel] = useState<PhaseRef | null>(null);
  const { b, isLoad, isReady, err, reload } = useBrulage(sel?.saison, sel?.phase);
  const { isRefresh, refresh } = useRefresh(() => reload(true));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={b ? `Saison ${b.saison}` : undefined} title="Brûlage">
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
          ? `Après ${plural(b.seuil, 'rencontre')} dans la phase, un joueur est brûlé : il ne peut plus jouer dans une équipe de numéro plus grand.`
          : 'La règle du brûlage est désactivée : le tableau montre seulement qui a joué où.'}
      </Text>
      {CHAMPS.map(({ key, title }) => {
        const list = b.joueurs.filter(j => j.championnat === key);
        return !!list.length && <Grille key={key} title={title} list={list} />;
      })}
      <Text style={[txt.sub, txt.para]}>
        Chaque case donne le numéro de l’équipe où le joueur a joué, d’après la feuille officielle de la FFTT, ou la
        composition de l’application tant qu’elle n’est pas publiée. En pointillés : composition publiée, match à venir.
      </Text>
    </>
  );
}

// One line per player, one column per journée, the team number in each cell.
function Grille({ title, list }: { title: string; list: BrulageJoueur[] }) {
  const jours = [...new Set(list.flatMap(j => j.matchs.map(m => m.journee)))].sort((x, y) => x - y);
  return (
    <Section title={title}>
      <List isFull>
        <View style={[gs.row, s.line, s.head]}>
          <View style={gs.fill} />
          {jours.map(n => (
            <Text key={n} style={[txt.sub, txt.num, s.cell]}>
              J{n}
            </Text>
          ))}
        </View>
        {list.map(j => (
          <View key={j.joueur_id} style={[gs.row, s.line]}>
            <View style={gs.fill}>
              <Text style={txt.body} numberOfLines={1}>
                {j.prenom} {j.nom}
              </Text>
              <Text style={txt.sub} numberOfLines={1}>
                {j.brule_en ? `Brûlé en équipe ${j.brule_en}` : 'Pas brûlé'}
              </Text>
            </View>
            {jours.map(n => {
              const ici = j.matchs.filter(m => m.journee === n);
              return (
                <View
                  key={n}
                  style={[gs.center, s.cell]}
                  accessible={ici.length > 0}
                  accessibilityLabel={ici.map(m => `Journée ${n}, équipe ${m.numero}${m.prevu ? ', prévu' : ''}`).join('. ')}
                >
                  {ici.map(m => (
                    <View key={m.numero} style={[gs.center, s.match, m.prevu && s.prevu]}>
                      <Text style={[txt.body, txt.num]}>{m.numero}</Text>
                    </View>
                  ))}
                </View>
              );
            })}
          </View>
        ))}
      </List>
    </Section>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  line: { gap: sp.xxs, minHeight: 52, paddingLeft: sp.lg, paddingRight: sp.sm, paddingVertical: sp.sm },
  head: { minHeight: 0 },
  cell: { width: 28, textAlign: 'center', gap: sp.xxs },
  match: { width: 24, height: 26, borderRadius: rad.xs, borderWidth: 1, borderColor: C.bgElevated, backgroundColor: C.bgElevated },
  prevu: { borderStyle: 'dashed', borderColor: C.textMuted, backgroundColor: 'transparent' },
});
