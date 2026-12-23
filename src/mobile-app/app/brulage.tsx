import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { JoueurSheet, ParEquipe, ParJoueur } from '@/components/equipes/BrulageViews';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Fold } from '@/components/ui/Fold';
import { List } from '@/components/ui/Group';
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

type Vue = 'joueur' | 'equipe';

// Captains and bureau: the teams still open to each player, before choosing a line-up.
export default function BrulageScreen() {
  const [sel, setSel] = useState<PhaseRef | null>(null);
  const [vue, setVue] = useState<Vue>('joueur');
  const { b, isLoad, isReady, err, isPart, reload } = useBrulage(sel?.saison, sel?.phase);
  const { isRefresh, refresh } = useRefresh(() => reload(true));

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back sub={b ? `${phaseLabel(b.phase)}, saison ${b.saison}` : undefined} title="Brûlage">
        {!!b && (
          <View style={s.tabs}>
            <Segmented
              opts={[1, 2].map(p => ({ key: String(p), label: phaseLabel(p) }))}
              value={String(sel?.phase ?? b.phase)}
              onChange={k => setSel({ saison: b.saison, phase: Number(k) })}
            />
            <Segmented
              opts={[
                { key: 'joueur', label: 'Par joueur' },
                { key: 'equipe', label: 'Par équipe' },
              ]}
              value={vue}
              onChange={setVue}
            />
          </View>
        )}
      </Header>
      {b ? (
        <ScrollView
          contentContainerStyle={s.body}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, refresh)}
        >
          <Body b={b} vue={vue} isPart={isPart} />
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={err} isLoad={isLoad} onRetry={() => reload()} empty={null} />
      )}
    </Screen>
  );
}

function Body({ b, vue, isPart }: { b: Brulage; vue: Vue; isPart: boolean }) {
  const router = useRouter();
  const [champ, setChamp] = useState<Championnat>('masculin');
  const [pick, setPick] = useState<BrulageJoueur | null>(null);
  const hasF = b.equipes.some(e => e.championnat === 'feminin');
  const list = b.joueurs.filter(j => j.championnat === (hasF ? champ : 'masculin'));

  if (!b.equipes.length) {
    return <Empty icon="flame-outline" title="Pas encore d’équipe" sub="Le tableau se remplit quand les équipes de la phase sont créées." />;
  }
  return (
    <>
      {isPart && (
        <Card style={[gs.row, s.lecture]}>
          <ActivityIndicator color={C.live} />
          <Text style={[txt.sub, txt.para, gs.fill]}>
            Lecture des feuilles de la FFTT : {b.feuilles.lues} sur {b.feuilles.jouees}. Le tableau n’est pas encore complet.
          </Text>
        </Card>
      )}
      {b.reconduites.map(r => (
        <Card key={r.rencontre_id} style={s.exempt}>
          <Text style={[txt.sub, txt.para]}>
            Journée {r.journee}, équipe {r.numero} {r.issue === 'exempt' ? 'exempte' : 'gagnante par forfait'} : sans feuille, ses
            joueurs de la journée précédente sont comptés d’office.
          </Text>
          {r.gere && (
            <Btn
              label="Saisir la feuille envoyée"
              size="sm"
              variant="secondary"
              onPress={() => router.push({ pathname: '/compo/[id]', params: { id: String(r.rencontre_id) } })}
            />
          )}
        </Card>
      ))}
      <View style={[gs.row, s.legende]}>
        <Repere style={s.oui} label="peut jouer" />
        <Repere style={s.non} label="ne peut plus" isBarre />
        <Repere style={s.sienne} label="son équipe" />
        {list.some(j => j.matchs.some(m => m.type !== 'feuille')) && <Repere style={s.vide} label="inscrit, sans jouer" />}
      </View>
      {hasF && (
        <Segmented
          opts={[
            { key: 'masculin', label: 'Masculin' },
            { key: 'feminin', label: 'Féminin' },
          ]}
          value={champ}
          onChange={setChamp}
        />
      )}
      {vue === 'joueur' ? (
        <ParJoueur key={champ} b={b} list={list} onPick={setPick} />
      ) : (
        <ParEquipe key={champ} b={b} list={list} onPick={setPick} />
      )}
      <Regle b={b} />
      <Text style={txt.sub}>Source : FFTT, feuilles de rencontre officielles. Touche un joueur pour voir le détail.</Text>
      <JoueurSheet b={b} j={pick} onClose={() => setPick(null)} />
    </>
  );
}

const Repere = ({ style, label, isBarre }: { style: object; label: string; isBarre?: boolean }) => (
  <View style={[gs.row, s.repere]}>
    <View style={[gs.center, s.carre, style]}>
      <Text style={[txt.sub, txt.num, isBarre && s.barre]}>3</Text>
    </View>
    <Text style={txt.sub}>{label}</Text>
  </View>
);

const Regle = ({ b }: { b: Brulage }) => (
  <List isFull>
    <Fold title="Comment marche le brûlage ?">
      {b.seuil ? (
        <>
          <Text style={[txt.sub, txt.para]}>
            Après {plural(b.seuil, 'match')} dans la phase, un joueur ne peut plus descendre. Un match en équipe 2 et un en
            équipe 3 : il est brûlé en 3, il joue encore en 1, 2 ou 3, plus en 4.
          </Text>
          <Text style={[txt.sub, txt.para]}>
            Un seul match compte par journée. Adversaire forfait ou équipe exempte : les joueurs inscrits sur la feuille comptent,
            même sans avoir joué (case au contour vide).
          </Text>
          <Text style={[txt.sub, txt.para]}>
            À la 2e journée, une équipe de quatre ne prend qu’un joueur qui a joué la 1re dans une équipe au-dessus. Tout repart à
            zéro à la phase suivante.
          </Text>
          <Text style={txt.sub}>Règlements sportifs de la FFTT, article II.112.</Text>
        </>
      ) : (
        <Text style={[txt.sub, txt.para]}>La règle est coupée dans les réglages du championnat : le tableau montre seulement qui a joué où.</Text>
      )}
    </Fold>
  </List>
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  tabs: { gap: sp.sm },
  lecture: { gap: sp.md },
  exempt: { gap: sp.md },
  legende: { columnGap: sp.lg, rowGap: sp.sm, flexWrap: 'wrap' },
  repere: { gap: 6 },
  carre: { width: 24, height: 25, borderRadius: rad.xs + 2, borderWidth: 1.5, borderColor: 'transparent' },
  oui: { backgroundColor: C.successMuted },
  non: {},
  sienne: { borderColor: C.primary },
  vide: { borderColor: C.border, borderWidth: 1 },
  barre: { textDecorationLine: 'line-through', color: C.textMuted },
});
