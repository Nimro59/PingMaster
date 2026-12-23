import { useLocalSearchParams, useRouter } from 'expo-router';
import { memo, useState } from 'react';
import { FlatList, KeyboardAvoidingView, StyleSheet, Text, View } from 'react-native';
import { LienBadge, LienRow } from '@/components/club/LienRow';
import { Btn } from '@/components/ui/Btn';
import { Empty } from '@/components/ui/Empty';
import { edge, Group } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { LoadState } from '@/components/ui/LoadState';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { C, gs, sp, txt } from '@/constants/theme';
import { useQui } from '@/hooks/useCompte';
import { useSession } from '@/hooks/useSession';
import type { Joueur, Lien } from '@/types';
import { catLabel, plural } from '@/utils/fmt';

const INTRO =
  'Choisis ton nom dans la liste des licenciés du club, puis ajoute tes enfants si tu en as. Le bureau valide chaque rattachement : tu pourras ensuite pointer la présence de chacun.';
const INTRO_BUREAU =
  'Choisis ton nom dans la liste des licenciés du club, puis ajoute tes enfants si tu en as. Avec ton rôle, tes rattachements sont validés directement.';

export default function QuiScreen() {
  const router = useRouter();
  const { from } = useLocalSearchParams<{ from?: string }>();
  const { can } = useSession();
  const [q, setQ] = useState('');
  const qui = useQui(q);
  const { mine, rows, total, picks, canMoi, lienOf, pickOf, toggle } = qui;
  const n = picks.length;
  const isBureau = can('bureau');

  const done = () => {
    if (from === 'compte' && router.canGoBack()) router.back();
    else router.dismissTo('/(tabs)');
  };

  const head = (
    <View style={s.head}>
      <Text style={[txt.sub, txt.para]}>{isBureau ? INTRO_BUREAU : INTRO}</Text>
      {qui.isSent && (
        <Notice
          tone="success"
          icon="checkmark-circle"
          text={
            isBureau
              ? 'Rattachement enregistré.'
              : 'Demande envoyée. Le bureau du club va la valider ; tu verras son statut ci-dessous.'
          }
        />
      )}
      {mine.length > 0 && (
        <Group title="Mes rattachements">
          {mine.map(l => (
            <LienRow key={l.id} l={l} />
          ))}
        </Group>
      )}
      {total > 0 && (
        <>
          <SearchInput placeholder="Nom ou prénom" value={q} onChangeText={setQ} />
          <Text style={[txt.sub, txt.num]}>{q.trim() ? plural(rows.length, 'résultat') : plural(total, 'licencié')}</Text>
        </>
      )}
    </View>
  );

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Qui es-tu ?" />
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <FlatList
          data={rows}
          keyExtractor={j => j.id.toString()}
          extraData={{ picks, mine, canMoi }}
          removeClippedSubviews={false}
          renderItem={({ item, index }) => (
            <View style={edge(index, rows.length)}>
              <JoueurRow j={item} lien={lienOf(item.id)} pick={pickOf(item.id)} canMoi={canMoi} onPick={toggle} />
            </View>
          )}
          ListHeaderComponent={head}
          ListEmptyComponent={
            <LoadState
              isReady={qui.isReady}
              err={qui.err}
              isLoad={qui.isLoad}
              onRetry={qui.reload}
              empty={total ? NO_HIT : NOT_YET}
            />
          }
          contentContainerStyle={s.list}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          showsVerticalScrollIndicator={false}
          refreshControl={pull(qui.isLoad, () => qui.reload())}
        />
        <View style={s.foot}>
          {!!qui.sendErr && <Notice text={qui.sendErr} />}
          {n > 0 && (
            <Btn
              size="lg"
              label={n === 1 ? 'Envoyer la demande' : `Envoyer les ${n} demandes`}
              isLoad={qui.isSend}
              onPress={qui.send}
            />
          )}
          <Btn
            variant={n ? 'ghost' : 'secondary'}
            label={mine.length ? 'Terminer' : 'Plus tard'}
            onPress={done}
          />
        </View>
      </KeyboardAvoidingView>
    </Screen>
  );
}

type RowProps = {
  j: Joueur;
  lien?: Lien;
  pick?: Lien['lien'];
  canMoi: boolean;
  onPick: (id: number, lien: Lien['lien']) => void;
};

const JoueurRow = memo(function JoueurRow({ j, lien, pick, canMoi, onPick }: RowProps) {
  const isLocked = !!lien && lien.statut !== 'refuse';
  const meta = catLabel(j.categorie);
  return (
    <View style={[s.card, !!pick && s.picked]}>
      <View style={[gs.row, s.top]}>
        <View style={gs.fill}>
          <Text style={txt.body} numberOfLines={1}>
            {j.nom.toUpperCase()} {j.prenom}
          </Text>
          {!!meta && (
            <Text style={txt.sub} numberOfLines={1}>
              {meta}
            </Text>
          )}
        </View>
        {!!lien && <LienBadge statut={lien.statut} />}
      </View>
      {!isLocked && (
        <View style={[gs.row, s.picks]}>
          {(canMoi || pick === 'moi') && (
            <Btn
              size="sm"
              icon={pick === 'moi' ? 'checkmark' : undefined}
              label="C’est moi"
              variant={pick === 'moi' ? 'primary' : 'secondary'}
              onPress={() => onPick(j.id, 'moi')}
              style={gs.fill}
            />
          )}
          <Btn
            size="sm"
            icon={pick === 'enfant' ? 'checkmark' : undefined}
            label="Mon enfant"
            variant={pick === 'enfant' ? 'primary' : 'secondary'}
            onPress={() => onPick(j.id, 'enfant')}
            style={gs.fill}
          />
        </View>
      )}
    </View>
  );
});

const NOT_YET = (
  <Empty
    icon="people-outline"
    title="Licenciés pas encore importés"
    sub="Le bureau n’a pas encore importé la liste des licenciés du club. Tu pourras faire ce rattachement plus tard depuis Mon compte."
  />
);

const NO_HIT = (
  <Empty
    icon="search"
    title="Aucun licencié trouvé"
    sub="Vérifie l’orthographe du nom ou du prénom. Si tu n’es pas dans la liste, demande au bureau du club de t’ajouter."
  />
);

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xl },
  head: { gap: sp.lg, marginBottom: sp.md },
  card: { gap: sp.md, padding: sp.lg },
  picked: { backgroundColor: C.bgElevated },
  top: { gap: sp.md },
  picks: { gap: sp.sm },
  foot: {
    gap: sp.sm,
    paddingHorizontal: sp.lg,
    paddingTop: sp.md,
    paddingBottom: sp.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: C.divider,
    backgroundColor: C.bgMain,
  },
});
