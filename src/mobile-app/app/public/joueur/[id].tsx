import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { FichePoints } from '@/components/fftt/FichePoints';
import { FicheSaison } from '@/components/fftt/FicheSaison';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { gs, sp, txt } from '@/constants/theme';
import { useFicheFFTT } from '@/hooks/useFiche';
import { progTone } from '@/hooks/useStats';
import type { CritTour, FicheFFTT, PartieFFTT } from '@/types';
import { catLabel, deltaDec, dmy, plural, SEXE_LABEL, sourceFFTT, TYPE_LABEL } from '@/utils/fmt';

type Vue = 'points' | 'saison' | 'parties';

const PERF = { perf: 'performance', contre: 'contre-performance' } as const;

export default function FicheFFTTScreen() {
  const router = useRouter();
  const { id, nom } = useLocalSearchParams<{ id: string; nom?: string }>();
  const { fiche, isLoad, isReady, isGone, err, retry, isRefresh, refresh } = useFicheFFTT(id);
  const [vue, setVue] = useState<Vue>('points');
  const title = fiche ? `${fiche.prenom} ${fiche.nom}` : nom || 'Joueur';
  const onTour = (t: CritTour) => router.push({ pathname: '/public/criterium/[id]', params: { id: t.tableau } });

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back={router.canGoBack()} caption="Fiche FFTT" title={title}>
        {!!fiche && (
          <Segmented
            opts={[
              { key: 'points', label: 'Points' },
              { key: 'saison', label: 'Saison' },
              { key: 'parties', label: 'Parties', count: fiche.parties.length },
            ]}
            value={vue}
            onChange={setVue}
          />
        )}
      </Header>
      {fiche ? (
        <ScrollView
          key={vue}
          contentContainerStyle={s.body}
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, refresh)}
        >
          {fiche.incomplet && (
            <Notice tone="live" icon="cloud-offline-outline" text="Une partie de la fiche FFTT est momentanément indisponible." />
          )}
          {vue === 'points' && (
            <>
              <Hero f={fiche} />
              <FichePoints f={fiche} />
            </>
          )}
          {vue === 'saison' && <FicheSaison f={fiche} onTour={onTour} />}
          {vue === 'parties' && <Parties f={fiche} />}
          <Text style={[txt.sub, txt.num, s.foot]}>{sourceFFTT(fiche.maj)}</Text>
        </ScrollView>
      ) : (
        <LoadState isReady={isReady} err={isGone ? null : err} isLoad={isLoad} onRetry={retry} empty={GONE} />
      )}
    </Screen>
  );
}

function Hero({ f }: { f: FicheFFTT }) {
  return (
    <Card style={[gs.row, s.hero]}>
      <Avatar name={`${f.prenom} ${f.nom}`} size={56} />
      <View style={[gs.fill, s.who]}>
        <Text style={txt.h2} numberOfLines={1}>
          {catLabel(f.categorie) ?? 'Catégorie inconnue'}
        </Text>
        <Text style={txt.sub} numberOfLines={1}>
          {[f.sexe ? SEXE_LABEL[f.sexe] : null, f.club].filter(Boolean).join(' · ')}
        </Text>
        <View style={[gs.row, s.tags]}>
          {!!f.type_licence && <Badge label={TYPE_LABEL[f.type_licence]} tone="accent" />}
          {!f.classe && <Badge label="Non classé" tone="muted" />}
        </View>
      </View>
    </Card>
  );
}

function Parties({ f }: { f: FicheFFTT }) {
  if (!f.parties.length) {
    return (
      <Section title="Parties de la saison">
        <Card>
          <Text style={[txt.sub, s.none]}>Aucune partie enregistrée à la FFTT cette saison.</Text>
        </Card>
      </Section>
    );
  }
  return (
    <Group title={`${plural(f.bilan.victoires, 'victoire')}, ${plural(f.bilan.defaites, 'défaite')}`}>
      {f.parties.map((p, i) => (
        <PartieRow key={`${p.date}-${i}`} p={p} />
      ))}
    </Group>
  );
}

function PartieRow({ p }: { p: PartieFFTT }) {
  const sub = [p.date ? dmy(p.date) : null, p.epreuve || null, p.forfait ? 'forfait' : null, p.perf ? PERF[p.perf] : null];
  return (
    <Row
      icon={p.perf === 'perf' ? 'flash-outline' : p.victoire ? 'checkmark-circle-outline' : 'close-circle-outline'}
      t={p.perf === 'perf' ? 'live' : p.victoire ? 'success' : 'danger'}
      label={`${p.adversaire}${p.classement ? ` (${p.classement})` : ''}`}
      sub={sub.filter(Boolean).join(' · ')}
      right={
        p.points != null ? (
          <Badge label={deltaDec(p.points)} tone={progTone(p.points)} />
        ) : p.validee ? undefined : (
          <Text style={txt.sub}>en attente</Text>
        )
      }
    />
  );
}

const GONE = (
  <Empty
    icon="person-remove-outline"
    title="Joueur introuvable"
    sub="Ce joueur n’est pas licencié au club cette saison."
  />
);

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, paddingBottom: sp.xxl, gap: sp.lg },
  hero: { gap: sp.md },
  who: { gap: sp.xs },
  tags: { gap: sp.sm, flexWrap: 'wrap', marginTop: sp.xs },
  none: { textAlign: 'center', paddingVertical: sp.md },
  foot: { textAlign: 'center' },
});
