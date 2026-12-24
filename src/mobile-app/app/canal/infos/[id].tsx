import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Viewer } from '@/components/club/PhotoGrid';
import { Resultats } from '@/components/discussion/Resultats';
import { AddMembresSheet, NomSalonSheet } from '@/components/discussion/SalonSheets';
import { Btn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { PersonRow } from '@/components/ui/PersonRow';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { useFocused } from '@/hooks/useApi';
import { matchQuand, setSuivi, usePhotosCanal } from '@/hooks/useCanaux';
import { setBlocage } from '@/hooks/usePrives';
import { salonApi, useMembres } from '@/hooks/useSalons';
import { useSession } from '@/hooks/useSession';
import type { CanalVue, MembreCanal } from '@/types';
import { nomEquipe, plural } from '@/utils/fmt';

const APERCU = 6;

const PRIVEE = 'Vous seuls lisez cette conversation. Les messages s’effacent après un an, ou avec l’un de vos deux comptes.';
const SALON =
  'Seuls ses membres voient ce groupe, pas même le bureau. Un nouveau membre ne voit que ce qui s’écrit depuis son arrivée. Les messages s’effacent après un an.';

// What a conversation is made of: who is in it, its photos, its notifications; for a group, who manages it.
export default function InfosScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const cid = Number(id) || 0;
  const router = useRouter();
  const { moi } = useSession();
  const { data: vue, err, isReady, run } = useFocused<CanalVue | null>(cid ? `/canaux/${cid}/messages?si=` : null, null);
  const { membres, reload: reloadMembres } = useMembres(cid);
  const photos = usePhotosCanal(cid);
  const [q, setQ] = useState('');
  const [vues, setVues] = useState<number | null>(null);
  const [isAll, setAll] = useState(false);
  const [sheet, setSheet] = useState<'nom' | 'ajout' | null>(null);
  const [qui, setQui] = useState<MembreCanal | null>(null);

  const canal = vue?.canal;
  if (!canal) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Conversation" />
        {isReady ? <Empty icon="cloud-offline-outline" title="Conversation indisponible" sub={err ?? undefined} /> : <Loader />}
      </Screen>
    );
  }

  const isPrive = canal.type === 'prive';
  const isSalon = canal.type === 'salon';
  const matchId = canal.match?.rencontre_id;
  const reload = () => {
    setSheet(null);
    setQui(null);
    run(true);
    reloadMembres();
  };

  const block = async () => {
    if (canal.autre && (await setBlocage({ id: canal.autre, prenom: canal.nom, nom: '' }, !canal.bloque))) run(true);
  };

  const quit = async (job: Promise<boolean>) => {
    if (await job) router.dismissTo('/chat');
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title={nomEquipe(canal.nom)} sub={canal.match ? matchQuand(canal.match) : isPrive ? 'Message privé' : plural(membres.length, 'membre')} />
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <SearchInput placeholder="Rechercher dans la conversation" value={q} onChangeText={setQ} />
        {q.trim().length > 1 ? (
          <Resultats q={q} canal={cid} />
        ) : (
          <>
            <List>
              <Row
                icon="notifications-outline"
                label="Notifications"
                sub={canal.suivi ? 'Prévenu des nouveaux messages' : 'Coupées pour cette conversation'}
                right={
                  <Toggle
                    value={canal.suivi}
                    label="Notifications de cette conversation"
                    onChange={async v => {
                      if (await setSuivi(cid, v)) run(true);
                    }}
                  />
                }
              />
              {!!matchId && (
                <Row
                  icon="tennisball-outline"
                  label="Voir le match"
                  sub="Équipe, horaires, itinéraire"
                  onPress={() => router.push({ pathname: '/rencontre/[id]', params: { id: String(matchId) } })}
                />
              )}
              {isSalon && canal.gere && <Row icon="create-outline" label="Renommer le groupe" onPress={() => setSheet('nom')} />}
            </List>

            {photos.length > 0 && (
              <Section title={plural(photos.length, 'photo')} more={photos.length > APERCU ? { label: isAll ? 'Réduire' : 'Tout voir', onPress: () => setAll(v => !v) } : undefined}>
                <View style={s.grille}>
                  {(isAll ? photos : photos.slice(0, APERCU)).map((p, i) => (
                    <Pressable key={p.id} onPress={() => setVues(i)} style={s.case} accessibilityRole="imagebutton" accessibilityLabel={`Voir la photo ${i + 1}`}>
                      <Image source={{ uri: p.mini }} style={s.img} />
                    </Pressable>
                  ))}
                </View>
              </Section>
            )}

            {!isPrive && (
              <Group title={plural(membres.length, 'membre')}>
                {isSalon && canal.gere && <Row icon="person-add-outline" label="Ajouter des membres" onPress={() => setSheet('ajout')} />}
                {membres.map(m => (
                  <PersonRow
                    key={m.id}
                    name={`${m.prenom} ${m.nom}`}
                    sub={m.id === moi?.id ? (m.gere ? 'Toi, tu gères le groupe' : 'Toi') : m.gere ? 'Gère le groupe' : null}
                    right={isSalon && canal.gere && m.id !== moi?.id ? <Ionicons name="ellipsis-horizontal" size={18} color={C.textMuted} /> : undefined}
                    onPress={isSalon && canal.gere && m.id !== moi?.id ? () => setQui(m) : undefined}
                  />
                ))}
              </Group>
            )}

            {(isPrive || isSalon) && <Text style={[txt.sub, txt.para]}>{isPrive ? PRIVEE : SALON}</Text>}
            {isPrive && <Btn label={canal.bloque ? 'Débloquer' : `Bloquer ${canal.nom}`} variant={canal.bloque ? 'secondary' : 'danger'} onPress={block} />}
            {isSalon && !!moi && (
              <View style={s.fin}>
                <Btn label="Quitter le groupe" variant="secondary" onPress={() => quit(salonApi.leave(cid, moi.id))} />
                {canal.gere && <Btn label="Supprimer le groupe" variant="danger" onPress={() => quit(salonApi.drop(cid))} />}
              </View>
            )}
          </>
        )}
      </ScrollView>

      <Viewer photos={photos} start={vues} onClose={() => setVues(null)} />
      <NomSalonSheet visible={sheet === 'nom'} canal={cid} nom={canal.nom} onClose={() => setSheet(null)} onDone={reload} />
      <AddMembresSheet visible={sheet === 'ajout'} canal={cid} dedans={membres.map(m => m.id)} onClose={() => setSheet(null)} onDone={reload} />
      <Sheet visible={!!qui} onClose={() => setQui(null)} title={qui ? `${qui.prenom} ${qui.nom}` : undefined} sub={qui?.gere ? 'Gère le groupe' : 'Membre du groupe'}>
        {!!qui && (
          <View style={s.fin}>
            <Btn
              label={qui.gere ? 'Ne gère plus le groupe' : 'Peut aussi gérer le groupe'}
              variant="secondary"
              onPress={async () => {
                if (await salonApi.manage(cid, qui, !qui.gere)) reload();
              }}
            />
            <Btn
              label="Retirer du groupe"
              variant="danger"
              onPress={async () => {
                if (await salonApi.remove(cid, qui)) reload();
              }}
            />
          </View>
        )}
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  grille: { flexDirection: 'row', flexWrap: 'wrap', gap: sp.xs },
  case: { width: '32.4%', aspectRatio: 1 },
  img: { ...gs.fill, borderRadius: rad.sm, backgroundColor: C.bgElevated },
  fin: { gap: sp.sm },
});
