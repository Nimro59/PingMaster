import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { AlertesBox } from '@/components/equipes/AlertesBox';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { C, gs, sp, txt } from '@/constants/theme';
import { champApi, DISPO, rencontreDay, useCandidats, useControle, useRencontre } from '@/hooks/useEquipes';
import type { Candidat } from '@/types';
import { ask, tell } from '@/utils/ask';
import { catLabel, dayLabel, ptsLabel, search } from '@/utils/fmt';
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
        <Header back caption="Composition" title="Composition" />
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
    if (publier && hot && !(await ask('Publier malgré les avertissements ?', `${hot} point(s) à vérifier.`, 'Publier'))) return;
    setLoad(true);
    const res = await champApi.compose(rid, sel, publier);
    setLoad(false);
    if (res) router.back();
  };

  const row = (j: Candidat, i: number) => {
    const isOn = sel.includes(j.joueur_id);
    const isOther = j.equipe?.id !== r.equipe.id;
    const brule = j.brule_en !== null && j.brule_en < r.equipe.numero;
    return (
      <Pressable
        key={j.joueur_id}
        onPress={() => flip(j.joueur_id)}
        accessibilityRole="checkbox"
        accessibilityState={{ checked: isOn }}
        style={({ pressed }) => [gs.row, s.cand, i > 0 && s.sep, pressed && s.pressed]}
      >
        <Ionicons name={isOn ? 'checkbox' : 'square-outline'} size={22} color={isOn ? C.primary : C.textMuted} />
        <View style={[gs.fill, s.candMid]}>
          <Text style={txt.body} numberOfLines={1}>
            {j.prenom} {j.nom}
          </Text>
          <Text style={[txt.sub, txt.num]} numberOfLines={1}>
            {[ptsLabel(j.points, true), isOther ? (j.equipe?.nom ?? 'sans équipe') : null, catLabel(j.categorie)]
              .filter(Boolean)
              .join(' · ')}
          </Text>
          <View style={[gs.row, s.badges]}>
            {j.dispo ? (
              <Badge label={DISPO[j.dispo].label} tone={DISPO[j.dispo].tone} icon={DISPO[j.dispo].icon} />
            ) : (
              <Badge label="Pas de réponse" tone="muted" />
            )}
            {j.brule_en !== null ? (
              <Badge label={`Brûlé en ${j.brule_en}`} tone={brule ? 'danger' : 'muted'} icon="flame-outline" />
            ) : (
              !!j.matchs.length && <Badge label={matchsLabel(j)} tone="muted" />
            )}
            {!!j.deja && <Badge label={`Aligné en ${j.deja}`} tone="live" />}
            {j.etranger && <Badge label="Étranger" tone="live" />}
            {j.mute && <Badge label="Muté" tone="accent" />}
            {j.type_licence === 'loisir' && <Badge label="Loisir" tone="live" />}
          </View>
          {!!j.commentaire && (
            <Text style={txt.sub} numberOfLines={2}>
              « {j.commentaire} »
            </Text>
          )}
        </View>
      </Pressable>
    );
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        caption={`J${r.journee} · ${dayLabel(rencontreDay(r))}${r.heure ? ` · ${r.heure}` : ''}`}
        title={`${r.equipe.nom} – ${r.adversaire}`}
      />
      <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
        <Section title={`Composition · ${sel.length}/${nb}`}>
          {sel.length ? (
            <Card pad={0} style={s.box}>
              {sel.map((jid, i) => {
                const j = byId.get(jid);
                return (
                  <View key={jid} style={[gs.row, s.line, i > 0 && s.sep]}>
                    <Text style={[s.pos, txt.num]}>{i + 1}</Text>
                    <View style={gs.fill}>
                      <Text style={txt.body} numberOfLines={1}>
                        {j ? `${j.prenom} ${j.nom}` : 'Joueur'}
                      </Text>
                      <Text style={[txt.sub, txt.num]}>
                        {ptsLabel(j?.points, true)}
                        {declined.has(jid) ? ' · a décliné' : ''}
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
            </Card>
          ) : (
            <Text style={txt.sub}>Coche les joueurs dans la liste ci-dessous, ou demande une proposition.</Text>
          )}
          <Btn label="Proposer une composition" icon="sparkles-outline" variant="secondary" isLoad={isProp} onPress={propose} />
          <Text style={txt.sub}>
            D’après les derniers joueurs de l’équipe, les disponibilités, le brûlage et les compositions déjà faites pour la
            journée. Rien n’est enregistré avant ton choix.
          </Text>
        </Section>

        <Section title="Contrôles réglementaires">
          <AlertesBox alertes={live ?? c.alertes} />
        </Section>

        <View style={s.actions}>
          <Btn
            label={r.publiee ? 'Enregistrer et prévenir' : 'Publier et convoquer'}
            icon="paper-plane-outline"
            size="lg"
            isLoad={isLoad}
            onPress={() => save(true)}
          />
          {!r.publiee && <Btn label="Enregistrer le brouillon" icon="save-outline" variant="secondary" onPress={() => save(false)} />}
          <Text style={txt.sub}>
            {r.publiee
              ? 'Les joueurs ajoutés reçoivent leur convocation, les joueurs retirés sont prévenus.'
              : 'Le brouillon reste invisible des joueurs ; la publication envoie les convocations.'}
          </Text>
        </View>

        <SearchInput value={q} onChangeText={setQ} placeholder="Rechercher un licencié" />
        {!!mine.length && (
          <Section title={`${r.equipe.nom} · ${mine.length}`}>
            <Card pad={0} style={s.box}>
              {mine.map(row)}
            </Card>
          </Section>
        )}
        {!!others.length && (
          <Section title={`Autres joueurs · ${others.length}`}>
            <Card pad={0} style={s.box}>
              {others.map(row)}
            </Card>
          </Section>
        )}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { padding: sp.lg, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  box: { overflow: 'hidden' },
  line: { gap: sp.xs, paddingLeft: sp.lg, paddingRight: sp.sm, paddingVertical: sp.sm },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pos: { width: 22, color: C.textMuted, fontSize: 16, fontWeight: '800', textAlign: 'center' },
  actions: { gap: sp.sm },
  cand: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md, alignItems: 'flex-start' },
  candMid: { gap: sp.xs },
  badges: { gap: sp.xs, flexWrap: 'wrap' },
  pressed: { backgroundColor: C.bgElevated },
});
