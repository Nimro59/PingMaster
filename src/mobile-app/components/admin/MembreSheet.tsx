import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { LienRow } from '@/components/club/LienRow';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Group, Row, Section } from '@/components/ui/Group';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { Sheet } from '@/components/ui/Sheet';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { MdpTmp } from '@/hooks/useAdmin';
import type { Compte, Role } from '@/types';
import { ago, dateLabel } from '@/utils/fmt';
import { ROLES, roleHint, roleLabel } from '@/utils/roles';

type Props = {
  c?: Compte;
  isMe: boolean;
  isBusy: boolean;
  tmp: MdpTmp | null;
  onRole: (c: Compte, role: Role) => void;
  onActif: (c: Compte, actif: boolean) => void;
  onMdp: (c: Compte) => void;
  onClose: () => void;
};

export function MembreSheet({ c, isMe, isBusy, tmp, onRole, onActif, onMdp, onClose }: Props) {
  if (!c) return null;

  const opts: SegOpt<Role>[] = ROLES.map(r => ({ key: r, label: roleLabel[r], disabled: isBusy }));
  const etat = isMe ? 'Tu ne peux pas désactiver ton propre compte' : c.actif ? 'Peut se connecter' : 'Connexion bloquée';

  return (
    <Sheet visible onClose={onClose} title={`${c.prenom} ${c.nom}${isMe ? ' (toi)' : ''}`} sub={c.email}>
      <ScrollView style={s.scroll} bounces={false} showsVerticalScrollIndicator={false}>
        <View style={s.body}>
          <Section title="Rôle">
            <Segmented opts={opts} value={c.role} onChange={r => onRole(c, r)} />
            <Text style={[txt.sub, txt.para, s.hint]}>{roleHint[c.role]}</Text>
          </Section>

          <Card pad={0} style={s.box}>
            <Row
              icon="power-outline"
              t={c.actif ? 'success' : 'muted'}
              label="Compte actif"
              sub={etat}
              right={
                <Toggle
                  value={c.actif}
                  onChange={v => onActif(c, v)}
                  disabled={isMe || isBusy}
                  label="Compte actif"
                />
              }
            />
          </Card>

          <View style={[gs.row, s.dates]}>
            <Info label="Inscrit le" value={dateLabel(c.cree_le)} />
            <Info label="Dernière connexion" value={c.derniere_connexion ? ago(c.derniere_connexion) : 'Jamais'} />
          </View>

          {c.joueurs.length ? (
            <Group title="Licenciés rattachés">
              {c.joueurs.map(l => (
                <LienRow key={l.id} l={l} isMine={false} />
              ))}
            </Group>
          ) : (
            <Section title="Licenciés rattachés">
              <Text style={txt.sub}>Aucun licencié rattaché à ce compte.</Text>
            </Section>
          )}

          {!isMe && (
            <Section title="Mot de passe oublié">
              <Btn
                label="Mot de passe temporaire"
                icon="key-outline"
                variant="secondary"
                disabled={isBusy}
                onPress={() => onMdp(c)}
              />
              {!!tmp && (
                <Card style={s.tmp}>
                  <Text style={txt.caption}>À transmettre à {c.prenom}</Text>
                  <Text selectable style={txt.code}>
                    {tmp.mdp}
                  </Text>
                  <Text style={[txt.sub, txt.para]}>
                    {tmp.fin} Il devra choisir son propre mot de passe à sa prochaine connexion.
                  </Text>
                </Card>
              )}
            </Section>
          )}
        </View>
      </ScrollView>
    </Sheet>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return (
    <View style={[gs.fill, s.info]}>
      <Text style={txt.caption}>{label}</Text>
      <Text style={[txt.body, txt.num]} numberOfLines={1}>
        {value}
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  scroll: { flexGrow: 0 },
  body: { gap: sp.xl, paddingBottom: sp.sm },
  hint: { marginLeft: sp.xs },
  box: { overflow: 'hidden' },
  dates: { gap: sp.md },
  info: { gap: sp.xs, padding: sp.md, borderRadius: rad.md, backgroundColor: C.bgCard },
  tmp: { gap: sp.sm, borderColor: C.primary },
});
