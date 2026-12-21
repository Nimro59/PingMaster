import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { PlayerPicker } from '@/components/club/PlayerPicker';
import { Avatar } from '@/components/ui/Avatar';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { gs, sp, txt } from '@/constants/theme';
import { usePlayers } from '@/hooks/usePlayers';
import { useSession } from '@/hooks/useSession';
import { findGuest, freePlayers, type Entry } from '@/hooks/useTournoi';
import type { Joueur, Participant } from '@/types';
import { ptsLabel } from '@/utils/fmt';

type Mode = 'membre' | 'invite';
type Pick = { mode: Mode; j: Joueur | null; nom: string; pts: string };

type Props = {
  parts: Participant[];
  isOrga: boolean;
  isDouble: boolean;
  isLoad: boolean;
  onAdd: (e: Entry) => Promise<boolean>;
};

const MODES: SegOpt<Mode>[] = [
  { key: 'membre', label: 'Membre' },
  { key: 'invite', label: 'Invité' },
];

const EMPTY: Pick = { mode: 'membre', j: null, nom: '', pts: '500' };

const isSet = (p: Pick) => (p.mode === 'membre' ? !!p.j : !!p.nom.trim() && !!p.pts);

function entry(p: Pick, isSecond: boolean): Entry {
  if (p.mode === 'membre') return isSecond ? { partenaire_id: p.j?.id } : { joueur_id: p.j?.id };
  const nom = p.nom.trim();
  const pts = parseInt(p.pts) || 0;
  return isSecond ? { nom_invite2: nom, points2: pts } : { nom_invite: nom, points: pts };
}

export function AddBar({ isOrga, ...rest }: Props) {
  return isOrga ? <OrgaBar {...rest} /> : <SelfBar {...rest} />;
}

function OrgaBar({ parts, isDouble, isLoad, onAdd }: Omit<Props, 'isOrga'>) {
  const { list } = usePlayers();
  const [a, setA] = useState<Pick>(EMPTY);
  const [b, setB] = useState<Pick>(EMPTY);
  const [resetKey, setResetKey] = useState(0);
  const free = useMemo(() => freePlayers(list, parts), [list, parts]);
  const isSame = isDouble && !!a.j && a.j.id === b.j?.id;
  const isOk = isSet(a) && (!isDouble || isSet(b)) && !isSame;

  const onSub = async () => {
    if (!(await onAdd({ ...entry(a, false), ...(isDouble ? entry(b, true) : {}) }))) return;
    setA(EMPTY);
    setB(EMPTY);
    setResetKey(k => k + 1);
  };

  return (
    <Card elevated style={s.card}>
      <Slot title={isDouble ? 'Joueur 1' : undefined} v={a} onChange={setA} free={free} resetKey={resetKey} />
      {isDouble && (
        <Slot title="Partenaire" v={b} onChange={setB} free={free.filter(j => j.id !== a.j?.id)} resetKey={resetKey} />
      )}
      <Btn label={isDouble ? 'Inscrire la paire' : 'Inscrire'} icon="person-add" onPress={onSub} isLoad={isLoad} disabled={!isOk} />
    </Card>
  );
}

type SlotProps = {
  title?: string;
  v: Pick;
  onChange: (p: Pick) => void;
  free: Joueur[];
  resetKey: number;
};

function Slot({ title, v, onChange, free, resetKey }: SlotProps) {
  return (
    <View style={s.slot}>
      {!!title && <Text style={txt.caption}>{title}</Text>}
      <Segmented opts={MODES} value={v.mode} onChange={mode => onChange({ ...EMPTY, mode })} />
      {v.mode === 'membre' ? (
        <PlayerPicker
          data={free}
          placeholder="Rechercher un membre du club"
          onSelect={j => onChange({ ...v, j })}
          resetKey={`${resetKey}-${v.mode}`}
          icon="search"
        />
      ) : (
        <Guest key={resetKey} v={v} onChange={onChange} />
      )}
    </View>
  );
}

// The licence number only fills the name and points, both still editable: it is neither kept nor shown.
function Guest({ v, onChange }: { v: Pick; onChange: (p: Pick) => void }) {
  const [lic, setLic] = useState('');
  const [club, setClub] = useState<string | null>(null);
  const [isLoad, setLoad] = useState(false);

  const onFind = async () => {
    setLoad(true);
    const r = await findGuest(lic);
    setLoad(false);
    if (!r) return;
    setClub(r.club);
    onChange({ ...v, nom: r.nom, pts: String(r.points ?? EMPTY.pts) });
  };

  return (
    <>
      <View style={[gs.row, s.guest]}>
        <Input
          icon="person-outline"
          placeholder="Nom de l’invité"
          value={v.nom}
          onChangeText={nom => onChange({ ...v, nom })}
          autoCapitalize="words"
          wrapStyle={gs.fill}
        />
        <Input
          placeholder="500"
          keyboardType="number-pad"
          maxLength={4}
          value={v.pts}
          onChangeText={pts => onChange({ ...v, pts })}
          style={txt.num}
          wrapStyle={s.pts}
          right={<Text style={txt.caption}>pts</Text>}
        />
      </View>
      <View style={[gs.row, s.guest]}>
        <Input
          icon="card-outline"
          placeholder="ou son n° de licence FFTT"
          keyboardType="number-pad"
          maxLength={10}
          value={lic}
          onChangeText={setLic}
          style={txt.num}
          wrapStyle={gs.fill}
        />
        <Btn label="Chercher" variant="secondary" isLoad={isLoad} disabled={!/^\d{4,10}$/.test(lic)} onPress={onFind} />
      </View>
      {club !== null && <Text style={txt.sub}>{[club, 'points du mois, source FFTT'].filter(Boolean).join(' · ')}</Text>}
    </>
  );
}

function SelfBar({ parts, isDouble, isLoad, onAdd }: Omit<Props, 'isOrga'>) {
  const router = useRouter();
  const { liens } = useSession();
  const players = usePlayers();
  const { list } = players;
  const [me, setMe] = useState<number | null>(null);
  const [mate, setMate] = useState<Joueur | null>(null);
  const [resetKey, setResetKey] = useState(0);
  // The links are the source; the club list only brings the points (an inactive licencié is missing from it).
  const free = useMemo(() => {
    const byId = new Map(list.map(j => [j.id, j]));
    const mine = liens.map(l => byId.get(l.joueur_id) ?? { id: l.joueur_id, prenom: l.prenom, nom: l.nom, points: null });
    return freePlayers(mine, parts);
  }, [liens, list, parts]);
  const mates = useMemo(() => freePlayers(list, parts).filter(j => j.id !== (me ?? free[0]?.id)), [list, parts, me, free]);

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
        <Btn label="Réessayer" icon="refresh" variant="secondary" isLoad={players.isLoad} onPress={() => players.reload()} />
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

  if (isDouble) {
    const who = me ?? free[0].id;
    const onPair = async () => {
      if (!mate || !(await onAdd({ joueur_id: who, partenaire_id: mate.id }))) return;
      setMate(null);
      setResetKey(k => k + 1);
    };
    return (
      <Card elevated style={s.card}>
        <Text style={txt.caption}>S’inscrire en double</Text>
        {free.length > 1 && (
          <Chips>
            {free.map(j => (
              <Chip key={j.id} label={j.prenom} isOn={j.id === who} onPress={() => setMe(j.id)} />
            ))}
          </Chips>
        )}
        <PlayerPicker data={mates} placeholder="Partenaire : un membre du club" onSelect={setMate} resetKey={resetKey} />
        <Btn label="Inscrire la paire" icon="people" onPress={onPair} isLoad={isLoad} disabled={!mate} />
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
          <Btn label="Inscrire" icon="person-add" size="sm" isLoad={isLoad} onPress={() => onAdd({ joueur_id: j.id })} />
        </View>
      ))}
    </Card>
  );
}

const s = StyleSheet.create({
  card: { gap: sp.md },
  slot: { gap: sp.sm },
  guest: { gap: sp.sm },
  pts: { width: 104 },
  self: { gap: sp.md },
});
