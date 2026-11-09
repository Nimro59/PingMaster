import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { PlayerPicker } from '@/components/club/PlayerPicker';
import { Avatar } from '@/components/ui/Avatar';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Input } from '@/components/ui/Input';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { gs, sp, txt } from '@/constants/theme';
import { usePlayers } from '@/hooks/usePlayers';
import { useSession } from '@/hooks/useSession';
import { freePlayers } from '@/hooks/useTournoi';
import type { Joueur, Participant } from '@/types';
import { ptsLabel } from '@/utils/fmt';

type Mode = 'membre' | 'invite';

type Props = {
  parts: Participant[];
  isOrga: boolean;
  isLoad: boolean;
  onMember: (j: Joueur) => Promise<boolean>;
  onGuest: (nom: string, pts: string) => Promise<boolean>;
};

const MODES: SegOpt<Mode>[] = [
  { key: 'membre', label: 'Membre' },
  { key: 'invite', label: 'Invité' },
];

export function AddBar({ isOrga, ...rest }: Props) {
  return isOrga ? <OrgaBar {...rest} /> : <SelfBar {...rest} />;
}

function OrgaBar({ parts, isLoad, onMember, onGuest }: Omit<Props, 'isOrga'>) {
  const { list } = usePlayers();
  const [mode, setMode] = useState<Mode>('membre');
  const [pick, setPick] = useState<Joueur | null>(null);
  const [resetKey, setResetKey] = useState(0);
  const [nom, setNom] = useState('');
  const [pts, setPts] = useState('500');
  const free = useMemo(() => freePlayers(list, parts), [list, parts]);
  const isMember = mode === 'membre';

  const onMode = (next: Mode) => {
    setMode(next);
    setPick(null);
  };

  const onSub = async () => {
    if (!isMember) {
      if (await onGuest(nom, pts)) setNom('');
      return;
    }
    if (pick && (await onMember(pick))) {
      setPick(null);
      setResetKey(k => k + 1);
    }
  };

  return (
    <Card elevated style={s.card}>
      <Segmented opts={MODES} value={mode} onChange={onMode} />
      {isMember ? (
        <PlayerPicker
          data={free}
          placeholder="Rechercher un membre du club"
          onSelect={setPick}
          resetKey={resetKey}
          icon="search"
        />
      ) : (
        <View style={[gs.row, s.guest]}>
          <Input
            icon="person-outline"
            placeholder="Nom de l’invité"
            value={nom}
            onChangeText={setNom}
            autoCapitalize="words"
            wrapStyle={gs.fill}
          />
          <Input
            placeholder="500"
            keyboardType="number-pad"
            maxLength={4}
            value={pts}
            onChangeText={setPts}
            style={txt.num}
            wrapStyle={s.pts}
            right={<Text style={txt.caption}>pts</Text>}
          />
        </View>
      )}
      <Btn
        label="Inscrire"
        icon="person-add"
        onPress={onSub}
        isLoad={isLoad}
        disabled={isMember ? !pick : !nom || !pts}
      />
    </Card>
  );
}

function SelfBar({ parts, isLoad, onMember }: Pick<Props, 'parts' | 'isLoad' | 'onMember'>) {
  const router = useRouter();
  const { liens } = useSession();
  const players = usePlayers();
  const { list } = players;
  // The links are the source; the club list only brings the points (an inactive licencié is missing from it).
  const free = useMemo(() => {
    const byId = new Map(list.map(j => [j.id, j]));
    const mine = liens.map(l => byId.get(l.joueur_id) ?? { id: l.joueur_id, prenom: l.prenom, nom: l.nom, points: null });
    return freePlayers(mine, parts);
  }, [liens, list, parts]);

  if (!liens.length) {
    return (
      <Card elevated style={s.card}>
        <Text style={txt.sub}>Rattache ton compte à ta licence pour pouvoir t’inscrire.</Text>
        <Btn label="Rattacher ma licence" icon="link" variant="secondary" onPress={() => router.push('/qui')} />
      </Card>
    );
  }

  if (!players.isReady) return null;

  if (players.err && !list.length) {
    return (
      <Card elevated style={s.card}>
        <Text style={txt.sub}>{players.err}</Text>
        <Btn
          label="Réessayer"
          icon="refresh"
          variant="secondary"
          isLoad={players.isLoad}
          onPress={() => players.reload()}
        />
      </Card>
    );
  }

  if (!free.length) {
    return (
      <Card elevated style={s.card}>
        <Text style={txt.sub}>
          {liens.length > 1 ? 'Tes licenciés rattachés sont inscrits.' : 'Tu es inscrit à ce tournoi.'}
        </Text>
      </Card>
    );
  }

  return (
    <Card elevated style={s.card}>
      <Text style={txt.caption}>S’inscrire</Text>
      {free.map(j => (
        <View key={j.id} style={[gs.row, s.self]}>
          <Avatar name={`${j.prenom} ${j.nom}`} size={36} />
          <View style={gs.fill}>
            <Text style={txt.body} numberOfLines={1}>
              {j.prenom} {j.nom}
            </Text>
            <Text style={[txt.sub, txt.num]}>{ptsLabel(j.points, true)}</Text>
          </View>
          <Btn label="Inscrire" icon="person-add" size="sm" isLoad={isLoad} onPress={() => onMember(j)} />
        </View>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  guest: { gap: sp.sm },
  pts: { width: 104 },
  self: { gap: sp.md },
});
