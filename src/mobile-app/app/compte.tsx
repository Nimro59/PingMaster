import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from 'react-native';
import { LienRow } from '@/components/club/LienRow';
import { RoleBadge } from '@/components/club/RoleBadge';
import { Avatar } from '@/components/ui/Avatar';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { MdpInput } from '@/components/ui/MdpInput';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { C, gs, sp, txt } from '@/constants/theme';
import { useCompte } from '@/hooks/useCompte';
import { useSession } from '@/hooks/useSession';

const GONE =
  'Ton compte, ton e-mail, ton mot de passe et tes rattachements sont supprimés immédiatement. Tes messages et annonces restent visibles, signés « Ancien membre ». Les fiches de licenciés et les résultats restent gérés par le club.';

export default function CompteScreen() {
  const router = useRouter();
  const { moi, club, logout } = useSession();
  const { ident, saveName, busy, unlink, del, remove, isRefresh, reload } = useCompte();
  const [prenom, setPrenom] = useState(moi?.prenom ?? '');
  const [nom, setNom] = useState(moi?.nom ?? '');
  const [mdp, setMdp] = useState('');
  const [isDel, setDel] = useState(false);

  if (!moi) return null;

  const name = `${moi.prenom} ${moi.nom}`;
  const isDirty = prenom.trim() !== moi.prenom || nom.trim() !== moi.nom;
  const isPending = moi.joueurs.some(l => l.statut === 'en_attente');

  const cancelDel = () => {
    setDel(false);
    setMdp('');
    del.setErr(null);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={club?.nom ?? 'Réglages'} title="Mon compte" />
      <KeyboardAvoidingView style={gs.fill} behavior="padding">
        <ScrollView
          contentContainerStyle={s.body}
          keyboardShouldPersistTaps="handled"
          showsVerticalScrollIndicator={false}
          refreshControl={pull(isRefresh, reload)}
        >
          <Card style={[gs.row, s.hero]}>
            <Avatar name={name} size={56} />
            <View style={[gs.fill, s.who]}>
              <Text style={txt.h2} numberOfLines={1}>
                {name}
              </Text>
              <Text style={txt.sub} numberOfLines={1}>
                {moi.email}
              </Text>
              <View style={[gs.row, s.tags]}>
                <RoleBadge role={moi.role} />
                <Text style={[txt.sub, gs.fill]} numberOfLines={1}>
                  {moi.club.nom}
                </Text>
              </View>
            </View>
          </Card>

          <Section title="Identité">
            <Card style={s.form}>
              <View style={[gs.row, s.pair]}>
                <Input
                  label="Prénom"
                  value={prenom}
                  onChangeText={setPrenom}
                  autoCapitalize="words"
                  autoComplete="given-name"
                  maxLength={60}
                  wrapStyle={gs.fill}
                />
                <Input
                  label="Nom"
                  value={nom}
                  onChangeText={setNom}
                  autoCapitalize="words"
                  autoComplete="family-name"
                  maxLength={60}
                  wrapStyle={gs.fill}
                />
              </View>
              <Input
                label="E-mail"
                icon="mail-outline"
                value={moi.email}
                editable={false}
                hint="Pour changer d’e-mail, demande à l’administrateur de l’application."
              />
              {!!ident.err && <Notice text={ident.err} />}
              {isDirty && (
                <Btn
                  label="Enregistrer"
                  icon="checkmark"
                  isLoad={ident.isLoad}
                  disabled={!prenom.trim() || !nom.trim()}
                  onPress={() => saveName(prenom, nom)}
                />
              )}
            </Card>
          </Section>

          <Section title="Mes licenciés">
            <Card pad={0} style={s.box}>
              {moi.joueurs.length ? (
                moi.joueurs.map((l, i) => (
                  <View key={l.id} style={i > 0 && s.sep}>
                    <LienRow
                      l={l}
                      right={
                        busy === l.id ? (
                          <ActivityIndicator color={C.danger} />
                        ) : (
                          <IconBtn
                            icon="trash-outline"
                            size={36}
                            color={C.danger}
                            bg={C.dangerMuted}
                            border="transparent"
                            label={`Retirer ${l.prenom} ${l.nom}`}
                            onPress={() => unlink(l)}
                          />
                        )
                      }
                    />
                  </View>
                ))
              ) : (
                <View style={[gs.row, s.none]}>
                  <Ionicons name="link-outline" size={18} color={C.textMuted} />
                  <Text style={[txt.sub, gs.fill]}>
                    Aucun licencié rattaché. Rattache ta licence (et celles de tes enfants) pour pointer les présences.
                  </Text>
                </View>
              )}
            </Card>
            {isPending && (
              <Text style={[txt.sub, s.note]}>Le bureau du club doit valider les demandes en attente.</Text>
            )}
            <Btn
              label="Ajouter un licencié"
              icon="person-add-outline"
              variant="secondary"
              onPress={() => router.push({ pathname: '/qui', params: { from: 'compte' } })}
            />
          </Section>

          <Group title="Sécurité et données">
            <Row
              icon="key-outline"
              t="primary"
              label="Changer de mot de passe"
              sub="Tes autres appareils seront déconnectés"
              onPress={() => router.push('/mdp')}
            />
            <Row
              icon="shield-checkmark-outline"
              t="success"
              label="Confidentialité"
              sub="Tes données et tes droits"
              onPress={() => router.push('/confidentialite')}
            />
          </Group>

          <Btn label="Se déconnecter" icon="log-out-outline" variant="secondary" onPress={logout} />

          <Section title="Zone sensible">
            <Card style={[s.form, s.danger]}>
              <View style={[gs.row, s.dangerHead]}>
                <Ionicons name="warning-outline" size={20} color={C.danger} />
                <Text style={[txt.body, s.dangerTitle]}>Supprimer mon compte</Text>
              </View>
              <Text style={[txt.sub, txt.para]}>{GONE}</Text>
              {isDel ? (
                <>
                  <MdpInput
                    label="Mot de passe"
                    placeholder="Confirme avec ton mot de passe"
                    value={mdp}
                    onChangeText={setMdp}
                    autoComplete="current-password"
                    textContentType="password"
                  />
                  {!!del.err && <Notice text={del.err} />}
                  <View style={[gs.row, s.pair]}>
                    <Btn label="Annuler" variant="ghost" onPress={cancelDel} style={gs.fill} />
                    <Btn
                      label="Supprimer"
                      icon="trash-outline"
                      variant="danger"
                      isLoad={del.isLoad}
                      disabled={!mdp}
                      onPress={() => remove(mdp)}
                      style={gs.fill}
                    />
                  </View>
                </>
              ) : (
                <Btn label="Supprimer mon compte" icon="trash-outline" variant="danger" onPress={() => setDel(true)} />
              )}
            </Card>
          </Section>
        </ScrollView>
      </KeyboardAvoidingView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.xl },
  hero: { gap: sp.md },
  who: { gap: sp.xxs },
  tags: { gap: sp.sm, marginTop: sp.xs },
  form: { gap: sp.lg },
  pair: { gap: sp.md, alignItems: 'flex-start' },
  box: { overflow: 'hidden' },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  none: { gap: sp.md, padding: sp.lg },
  note: { marginLeft: sp.xs },
  danger: { borderColor: C.dangerMuted },
  dangerHead: { gap: sp.sm },
  dangerTitle: { color: C.danger },
});
