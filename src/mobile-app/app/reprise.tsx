import { ScrollView, StyleSheet, Text } from 'react-native';
import { ReponseForm } from '@/components/reprise/ReponseForm';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { sp, txt } from '@/constants/theme';
import { ditReprise, useReprise } from '@/hooks/useReprise';
import { useRefresh } from '@/hooks/useStats';
import { dayLong, parseDay } from '@/utils/fmt';

const jour = (iso: string) => {
  const d = parseDay(iso);
  return d ? dayLong(d, false).toLowerCase() : iso;
};

// Next season, for me and my children: an intention, not an enrolment.
export default function RepriseScreen() {
  const { data, isReady, err, isLoad, run, busy, answer } = useReprise();
  const { isRefresh, refresh } = useRefresh(() => run(true));
  const c = data.campagne;

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title={c ? `Saison ${c.saison}` : 'Saison prochaine'} sub={c?.ouverte ? `À dire avant le ${jour(c.fin)}` : undefined} />
      {c && data.joueurs.length ? (
        <ScrollView
          contentContainerStyle={s.body}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, refresh)}
        >
          <Text style={[txt.body, txt.para]}>
            {c.mot || 'Dis au bureau si tu reprends : il prépare les équipes et les groupes. Rien n’est définitif, tu peux changer d’avis.'}
          </Text>
          {!c.ouverte && <Notice text="La date est passée. Pour changer ta réponse, préviens le bureau." tone="muted" />}
          {data.joueurs.map(j => (
            <Section key={j.joueur_id} title={`${j.prenom} ${j.nom}`} sub={j.reponse ? ditReprise(j.reponse) : undefined}>
              {c.ouverte && j.repondre ? (
                <Card>
                  <ReponseForm value={j.reponse} type={j.type_licence} isLoad={busy === j.joueur_id} onSave={f => answer(j.joueur_id, f)} />
                </Card>
              ) : (
                !j.reponse && (
                  <Text style={[txt.sub, txt.para]}>
                    {j.repondre ? 'Aucune réponse donnée.' : 'Pour un mineur, c’est un parent rattaché qui répond ; un adulte répond pour lui-même.'}
                  </Text>
                )
              )}
            </Section>
          ))}
        </ScrollView>
      ) : (
        <LoadState
          isReady={isReady}
          err={err}
          isLoad={isLoad}
          onRetry={() => run()}
          empty={
            <Empty
              icon="calendar-outline"
              title="Rien à répondre pour l’instant"
              sub={c ? 'Rattache d’abord ta licence, dans Mon compte.' : 'En fin de saison, le bureau demandera ici qui reprend.'}
            />
          }
        />
      )}
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
});
