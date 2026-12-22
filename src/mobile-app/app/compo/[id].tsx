import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { AlertesBox } from '@/components/equipes/AlertesBox';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Empty, Loader } from '@/components/ui/Empty';
import { List, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import { champApi, DISPO, useCandidats, useControle, useRencontre } from '@/hooks/useEquipes';
import type { Candidat } from '@/types';
import { ask, tell } from '@/utils/ask';
import { catLabel, plural, ptsLabel, search } from '@/utils/fmt';
import { hap } from '@/utils/hap';

const matchsLabel = (c: Candidat) => c.matchs.map(m => `J${m.journee} en ${m.numero}`).join(', ');

export default function CompoScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const rid = Number(id) || 0;
  const { r } = useRencontre(rid);
  const { c, isReady, err } = useCandidats(rid);
  const [sel, setSel] = useState<number[] | null>(null);
  const [q, setQ] = useState('');
  const [isLoad, setLoad] = useState(false);
  const [isProp, setProp] = useState(false);
  const live = useControle(rid, sel);

  useEffect(() => {
    if (c && sel === null) setSel(c.compo.map(x => x.joueur_id));
  }, [c, sel]);

  const byId = useMemo(() => new Map((c?.joueurs ?? []).map(j => [j.joueur_id, j])), [c]);
  const declined = useMemo(() => new Set((c?.compo ?? []).filter(x => x.statut === 'decline').map(x => x.joueur_id)), [c]);
  const hits = useMemo(() => search(c?.joueurs ?? [], q, j => `${j.nom} ${j.prenom}`), [c, q]);

  if (!c || !r || sel === null) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Composition" />
        {!isReady ? <Loader /> : <Empty icon="people-outline" title="Composition indisponible" sub={err ?? undefined} />}
      </Screen>
    );
  }

  const nb = r.equipe.nb_joueurs;
  const mine = hits.filter(j => j.equipe?.id === r.equipe.id);
  const others = hits.filter(j => j.equipe?.id !== r.equipe.id);

  const flip = (jid: number) => {
    if (sel.includes(jid)) {
      setSel(sel.filter(x => x !== jid));
      return;
    }
    if (sel.length >= nb) {
      hap.err();
      tell('Équipe complète', `${nb} joueurs au plus : retire d’abord un joueur.`);
      return;
    }
    hap.tap();
    setSel([...sel, jid]);
  };

  const move = (i: number, by: number) => {
    const next = [...sel];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    setSel(next);
  };

  // Nothing is saved: the proposal only fills the line-up, which stays editable.
  const propose = async () => {
    if (sel.length && !(await ask('Remplacer la composition ?', 'La proposition remplace les joueurs cochés.', 'Remplacer'))) return;
    setProp(true);
    const res = await champApi.suggest(rid);
    setProp(false);
    if (!res) return;
    if (!res.joueurs.length) {
      tell('Aucune proposition', 'Aucun joueur disponible ne peut être aligné dans cette équipe.');
      return;
    }
    setSel(res.joueurs);
  };

  const save = async (publier: boolean) => {
    const hot = (live ?? c.alertes).filter(a => a.niveau === 'alerte').length;
    if (publier && hot && !(await ask('Publier malgré les avertissements ?', `${plural(hot, 'point')} à vérifier.`, 'Publier'))) return;
    setLoad(true);
    const res = await champApi.compose(rid, sel, publier);
    setLoad(false);
    if (res) router.back();
  };

  const row = (j: Candidat) => {
    const isOn = sel.includes(j.joueur_id);
    const isOther = j.equipe?.id !== r.equipe.id;
    const brule = j.brule_en !== null && j.brule_en < r.equipe.numero;
    const alertes = [
      brule && { label: `Brûlé en ${j.brule_en}`, tone: 'danger' as const },
      j.deja && { label: `Déjà en ${j.deja}`, tone: 'live' as const },
      j.etranger && { label: 'Étranger', tone: 'live' as const },
      j.mute && { label: 'Muté', tone: 'live' as const },
      j.type_licence === 'loisir' && { label: 'Loisir', tone: 'live' as const },
    ].filter(x => !!x);
    return (
      <Pressable
        key={j.joueur_id}
        onPress={() => flip(j.joueur_id)}
        accessibilityRole="checkbox"
        accessibilityState={{ checked: isOn }}
        style={({ pressed }) => [gs.row, s.cand, pressed && s.pressed]}
      >
        <Ionicons name={isOn ? 'checkbox' : 'square-outline'} size={22} color={isOn ? C.primary : C.textMuted} />
        <View style={[gs.fill, s.candMid]}>
          <Text style={txt.body} numberOfLines={1}>
            {j.prenom} {j.nom}
          </Text>
          <Text style={[txt.sub, txt.num]}>
            {[ptsLabel(j.points, true), isOther ? (j.equipe?.nom ?? 'sans équipe') : null, catLabel(j.categorie)].filter(Boolean).join(', ')}
          </Text>
          {isOther && j.brule_en === null && !!j.matchs.length && <Text style={[txt.sub, txt.num]}>A joué {matchsLabel(j)}</Text>}
          {!!j.commentaire && <Text style={txt.sub}>« {j.commentaire} »</Text>}
          {alertes.length > 0 && (
            <View style={[gs.row, s.badges]}>
              {alertes.map(x => (
                <Badge key={x.label} label={x.label} tone={x.tone} />
              ))}
            </View>
          )}
        </View>
        <Text style={[txt.sub, s.dispo, !!j.dispo && { color: tone[DISPO[j.dispo].tone].fg }]}>
          {j.dispo ? DISPO[j.dispo].label : 'Pas de réponse'}
        </Text>
      </Pressable>
    );
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Composition" sub={`Équipe ${r.equipe.numero} contre ${r.adversaire}, journée ${r.journee}`} />
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <Section title={`${sel.length} joueur${sel.length > 1 ? 's' : ''} sur ${nb}`}>
          {sel.length ? (
            <List isFull>
              {sel.map((jid, i) => {
                const j = byId.get(jid);
                return (
                  <View key={jid} style={[gs.row, s.line]}>
                    <Text style={[txt.h3, txt.num, s.pos]}>{i + 1}</Text>
                    <View style={gs.fill}>
                      <Text style={txt.body} numberOfLines={1}>
                        {j ? `${j.prenom} ${j.nom}` : 'Joueur'}
                      </Text>
                      <Text style={[txt.sub, txt.num]}>
                        {ptsLabel(j?.points, true)}
                        {declined.has(jid) ? ', a décliné' : ''}
                      </Text>
                    </View>
                    <IconBtn icon="chevron-up" size={32} label="Monter" disabled={i === 0} onPress={() => move(i, -1)} />
                    <IconBtn
                      icon="chevron-down"
                      size={32}
                      label="Descendre"
                      disabled={i === sel.length - 1}
                      onPress={() => move(i, 1)}
                    />
                    <IconBtn icon="close" size={32} label="Retirer" onPress={() => flip(jid)} />
                  </View>
                );
              })}
            </List>
          ) : (
            <Text style={txt.sub}>Coche les joueurs plus bas, ou demande une proposition.</Text>
          )}
          <Btn label="Proposer une composition" variant="secondary" isLoad={isProp} onPress={propose} />
          <Text style={[txt.sub, txt.para]}>
            D’après les derniers joueurs de l’équipe, les disponibilités, le brûlage et les autres compositions de la
            journée. Rien n’est enregistré avant ton choix.
          </Text>
        </Section>

        <Section title="Contrôles réglementaires">
          <AlertesBox alertes={live ?? c.alertes} />
        </Section>

        <SearchInput value={q} onChangeText={setQ} placeholder="Rechercher un licencié" />
        {!!mine.length && (
          <Section title="Joueurs de l’équipe">
            <List isFull>{mine.map(row)}</List>
          </Section>
        )}
        {!!others.length && (
          <Section title="Autres joueurs du club">
            <List isFull>{others.map(row)}</List>
          </Section>
        )}
      </ScrollView>
      <View style={s.foot}>
        <Text style={txt.sub}>
          {r.publiee
            ? 'Les joueurs ajoutés sont convoqués, les joueurs retirés sont prévenus.'
            : 'Un brouillon reste invisible des joueurs. La publication les convoque.'}
        </Text>
        <View style={[gs.row, s.actions]}>
          {!r.publiee && <Btn label="Brouillon" variant="secondary" onPress={() => save(false)} />}
          <Btn
            label={r.publiee ? 'Enregistrer et prévenir' : 'Publier et convoquer'}
            isLoad={isLoad}
            style={gs.fill}
            onPress={() => save(true)}
          />
        </View>
      </View>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, gap: sp.xl, paddingBottom: sp.xl },
  line: { gap: sp.xs, paddingLeft: sp.lg, paddingRight: sp.sm, paddingVertical: sp.sm },
  pos: { width: 22, color: C.textSub },
  cand: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md, alignItems: 'flex-start' },
  candMid: { gap: sp.xxs },
  dispo: { lineHeight: 21, textAlign: 'right' },
  badges: { gap: sp.xs, flexWrap: 'wrap', marginTop: sp.xxs },
  pressed: { backgroundColor: C.bgElevated },
  foot: { gap: sp.sm, padding: sp.lg, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  actions: { gap: sp.sm },
});
