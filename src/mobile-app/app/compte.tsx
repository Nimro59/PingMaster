import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, KeyboardAvoidingView, ScrollView, StyleSheet, Text, View } from 'react-native';
import { LienRow } from '@/components/club/LienRow';
import { RoleBadge } from '@/components/club/RoleBadge';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { MdpInput } from '@/components/ui/MdpInput';
import { Notice } from '@/components/ui/Notice';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, sp, txt } from '@/constants/theme';
import { useCompte } from '@/hooks/useCompte';
import { useSession } from '@/hooks/useSession';
import { useSuivi } from '@/hooks/useSuivi';
import type { SuiviLicencie } from '@/types';

const GONE =
  'Ton compte, ton e-mail, ton mot de passe et tes rattachements sont supprimés immédiatement. Tes messages et annonces restent visibles, signés « Ancien membre ». Les fiches de licenciés et les résultats restent gérés par le club.';

export default function CompteScreen() {
  const router = useRouter();
  const { moi, club, logout } = useSession();
  const { ident, saveName, contact, saveContact, busy, unlink, del, remove, others, isRefresh, reload } = useCompte();
  const { suivi, busy: imgBusy, setImage, reload: reloadSuivi } = useSuivi();
  const [prenom, setPrenom] = useState(moi?.prenom ?? '');
  const [nom, setNom] = useState(moi?.nom ?? '');
  const [tel, setTel] = useState(moi?.telephone ?? '');
  const [annu, setAnnu] = useState(!!moi?.annuaire);
  const [mdp, setMdp] = useState('');
  const [isDel, setDel] = useState(false);

  if (!moi) return null;

  const name = `${moi.prenom} ${moi.nom}`;
  const isDirty = prenom.trim() !== moi.prenom || nom.trim() !== moi.nom;
  const isPending = moi.joueurs.some(l => l.statut === 'en_attente');
  const isContactDirty = tel.trim() !== (moi.telephone ?? '') || annu !== moi.annuaire;
  const licencies = suivi?.licencies ?? [];
  const dossiers = licencies.filter(l => l.dossier);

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
          refreshControl={pull(isRefresh, () => Promise.all([reload(), reloadSuivi(true)]))}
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

          <Section title="Téléphone et annuaire">
            <Card style={s.form}>
              <Input
                label="Téléphone (facultatif)"
                icon="call-outline"
                placeholder="06 12 34 56 78"
                value={tel}
                onChangeText={setTel}
                keyboardType="phone-pad"
                autoComplete="tel"
                maxLength={25}
              />
              <View style={[gs.row, s.toggle]}>
                <View style={gs.fill}>
                  <Text style={txt.body}>Visible dans l’annuaire du club</Text>
                  <Text style={[txt.sub, txt.para]}>
                    Les membres connectés voient ton numéro, pour le covoiturage notamment. Tu peux le retirer à tout moment.
                  </Text>
                </View>
                <Toggle value={annu && !!tel.trim()} label="Visible dans l’annuaire" onChange={setAnnu} disabled={!tel.trim()} />
              </View>
              {!!contact.err && <Notice text={contact.err} />}
              {isContactDirty && (
                <Btn label="Enregistrer" icon="checkmark" isLoad={contact.isLoad} onPress={() => saveContact(tel, annu)} />
              )}
            </Card>
          </Section>

          {licencies.length > 0 && (
            <Section title="Droit à l’image">
              <Text style={[txt.sub, txt.para, s.note]}>
                Photos du club : application, site, réseaux sociaux et presse. Sans réponse, aucune photo n’est publiée.
                Pour un mineur, c’est un parent rattaché qui répond.
              </Text>
              <Card pad={0} style={s.box}>
                {licencies.map((l, i) => (
                  <ImageRow key={l.joueur_id} l={l} isFirst={i === 0} isBusy={imgBusy === l.joueur_id} onSet={v => setImage(l.joueur_id, v)} />
                ))}
              </Card>
            </Section>
          )}

          {dossiers.length > 0 && (
            <Section title={`Dossier d’inscription ${suivi?.saison ?? ''}`}>
              <Card pad={0} style={s.box}>
                {dossiers.map((l, i) => (
                  <View key={l.joueur_id} style={[s.line, i > 0 && s.sep]}>
                    <View style={gs.between}>
                      <Text style={txt.body}>
                        {l.prenom} {l.nom}
                      </Text>
                      <Badge
                        label={l.dossier?.complet ? 'Complet' : 'Incomplet'}
                        tone={l.dossier?.complet ? 'success' : 'danger'}
                        icon={l.dossier?.complet ? 'checkmark-circle' : 'alert-circle'}
                      />
                    </View>
                    {!l.dossier?.complet && <Text style={txt.sub}>Il manque : {l.dossier?.manque.join(', ')}</Text>}
                    {!!l.dossier?.licence_fftt && <Text style={txt.sub}>Licence de la saison validée (source FFTT)</Text>}
                  </View>
                ))}
              </Card>
              <Text style={[txt.sub, s.note]}>Statuts tenus par le bureau : aucun document n’est enregistré dans l’application.</Text>
            </Section>
          )}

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
              icon="phone-portrait-outline"
              t="live"
              label="Déconnecter mes autres appareils"
              sub="Téléphone perdu, ordinateur partagé"
              onPress={others}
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

type ImageProps = { l: SuiviLicencie; isFirst: boolean; isBusy: boolean; onSet: (v: boolean) => void };

function ImageRow({ l, isFirst, isBusy, onSet }: ImageProps) {
  const st =
    l.image === null
      ? { label: 'Sans réponse', tone: 'muted' as const }
      : l.image
        ? { label: l.image_source === 'papier' ? 'Autorisé (papier)' : 'Autorisé', tone: 'success' as const }
        : { label: l.image_source === 'papier' ? 'Refusé (papier)' : 'Refusé', tone: 'danger' as const };
  return (
    <View style={[s.line, !isFirst && s.sep]}>
      <View style={gs.between}>
        <Text style={[txt.body, gs.fill]} numberOfLines={1}>
          {l.prenom} {l.nom}
        </Text>
        <Badge label={st.label} tone={st.tone} />
      </View>
      {l.repondre ? (
        <View style={[gs.row, s.pair]}>
          <Btn
            label="J’autorise"
            size="sm"
            icon="camera-outline"
            variant={l.image === true ? 'primary' : 'secondary'}
            isLoad={isBusy}
            onPress={() => l.image !== true && onSet(true)}
            style={gs.fill}
          />
          <Btn
            label="Je refuse"
            size="sm"
            variant={l.image === false ? 'danger' : 'secondary'}
            onPress={() => l.image !== false && onSet(false)}
            style={gs.fill}
          />
        </View>
      ) : (
        <Text style={txt.sub}>{l.mineur ? 'Réponse d’un parent rattaché.' : 'Réponse de l’intéressé, depuis son compte.'}</Text>
      )}
    </View>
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
  toggle: { gap: sp.md },
  line: { gap: sp.sm, padding: sp.lg },
  danger: { borderColor: C.dangerMuted },
  dangerHead: { gap: sp.sm },
  dangerTitle: { color: C.danger },
});
