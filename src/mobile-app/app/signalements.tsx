import { Ionicons } from '@expo/vector-icons';
import { useEffect, useState } from 'react';
import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { edge, Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { useApi } from '@/hooks/useApi';
import { useSalle } from '@/hooks/usePhotos';
import { useRefresh } from '@/hooks/useStats';
import { SIGNAL, STATUT_SIGNAL, useSignalements, type SignalForm } from '@/hooks/useVie';
import type { Membre, SignalCategorie, SignalStatut, Signalement } from '@/types';
import { ago, fold, search } from '@/utils/fmt';

const CATS = Object.keys(SIGNAL) as SignalCategorie[];
const STATUTS = Object.keys(STATUT_SIGNAL) as SignalStatut[];
const NEW: SignalForm = { categorie: 'table', objet: '', detail: '' };

export default function SignalementsScreen() {
  const { signalements, isReady, err, reload, send, follow, remove } = useSignalements();
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const [isNew, setNew] = useState(false);
  const [cur, setCur] = useState<Signalement | null>(null);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Matériel et salle" />
      <FlatList
        data={signalements}
        keyExtractor={x => String(x.id)}
        renderItem={({ item, index }) => (
          <View style={edge(index, signalements.length)}>
            <SignalRow x={item} onPress={item.gerer || item.moi ? () => setCur(item) : undefined} />
          </View>
        )}
        contentContainerStyle={s.list}
        refreshControl={pull(isRefresh, refresh)}
        ListHeaderComponent={
          <View style={s.head}>
            <Porteurs />
            <Text style={[txt.sub, txt.para]}>
              Une table abîmée, un filet cassé, plus de balles ? Signale-le : l’encadrement le voit et indique quand c’est réglé.
            </Text>
          </View>
        }
        ListEmptyComponent={
          !isReady ? (
            <Loader />
          ) : (
            <Empty
              icon={err ? 'cloud-offline-outline' : 'checkmark-done-outline'}
              title={err ? 'Chargement impossible' : 'Rien à signaler'}
              sub={err ?? 'Le matériel est en ordre.'}
            />
          )
        }
      />
      <Fab icon="megaphone-outline" label="Signaler" onPress={() => setNew(true)} />
      <NewSheet visible={isNew} onClose={() => setNew(false)} onSend={async f => (await send(f)) && setNew(false)} />
      <FollowSheet
        x={cur}
        onClose={() => setCur(null)}
        onSave={async (st, rep) => cur && (await follow(cur, st, rep)) && setCur(null)}
        onDelete={async () => cur && (await remove(cur)) && setCur(null)}
      />
    </Screen>
  );
}

// « Table 4 » already says it is a table.
const nomDe = ({ categorie, objet }: Signalement) => {
  const { label } = SIGNAL[categorie];
  return !objet ? label : fold(objet).startsWith(fold(label)) ? objet : `${label}, ${objet}`;
};

function SignalRow({ x, onPress }: { x: Signalement; onPress?: () => void }) {
  const c = SIGNAL[x.categorie];
  const st = STATUT_SIGNAL[x.statut];
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? 'button' : undefined}
      style={({ pressed }) => [gs.row, s.row, pressed && s.pressed]}
    >
      <View style={[gs.center, s.tile]}>
        <Ionicons name={c.icon} size={18} color={C.textSub} />
      </View>
      <View style={[gs.fill, s.info]}>
        <View style={[gs.row, s.top]}>
          <Text style={[txt.body, gs.fill]} numberOfLines={1}>
            {nomDe(x)}
          </Text>
          <Badge label={st.label} tone={st.tone} />
        </View>
        <Text style={[txt.sub, txt.para]}>{x.detail}</Text>
        {!!x.reponse && <Text style={[txt.sub, txt.para, s.reponse]}>Réponse : {x.reponse}</Text>}
        <Text style={txt.sub}>
          {x.auteur}, {ago(x.cree_le).toLowerCase()}
        </Text>
      </View>
    </Pressable>
  );
}

// Bureau: the key holders, who tell on the home screen whether the hall is open today.
function Porteurs() {
  const { salle, porteur } = useSalle();
  const [isAdd, setAdd] = useState(false);
  const [q, setQ] = useState('');
  const membres = useApi<Membre[]>('/chat/membres', []);
  const { run } = membres;
  useEffect(() => {
    if (isAdd) run(true);
  }, [isAdd, run]);
  if (!salle?.gerer) return null;
  const ids = new Set((salle.porteurs ?? []).map(p => p.id));
  const choix = search(membres.data.filter(m => !ids.has(m.id)), q, m => `${m.prenom} ${m.nom}`).slice(0, 30);

  return (
    <>
      <Group title="Porteurs de clé" sub="Ils disent sur l’accueil si la salle est ouverte">
        {(salle.porteurs ?? []).map(p => (
          <Row
            key={p.id}
            icon="key-outline"
            label={`${p.prenom} ${p.nom}`}
            right={<Btn label="Retirer" size="sm" variant="ghost" onPress={() => porteur(p.id, false)} />}
          />
        ))}
        <Row icon="add" label="Ajouter un porteur de clé" onPress={() => setAdd(true)} />
      </Group>
      <Sheet visible={isAdd} onClose={() => setAdd(false)} title="Porteur de clé" sub="Il pourra dire si la salle est ouverte" full>
        <View style={s.form}>
          <SearchInput value={q} onChangeText={setQ} placeholder="Prénom, nom" />
          {choix.map(m => (
            <Row
              key={m.id}
              icon="person-outline"
              label={`${m.prenom} ${m.nom}`}
              onPress={async () => {
                if (await porteur(m.id, true)) setAdd(false);
              }}
            />
          ))}
        </View>
      </Sheet>
    </>
  );
}

type NewProps = { visible: boolean; onClose: () => void; onSend: (f: SignalForm) => void };

function NewSheet({ visible, onClose, onSend }: NewProps) {
  const [f, setF] = useState<SignalForm>(NEW);
  useEffect(() => {
    if (visible) setF(NEW);
  }, [visible]);
  return (
    <Sheet visible={visible} onClose={onClose} title="Signaler un problème">
      <View style={s.form}>
        <Chips>
          {CATS.map(k => (
            <Chip key={k} label={SIGNAL[k].label} isOn={f.categorie === k} isDot={false} onPress={() => setF({ ...f, categorie: k })} />
          ))}
        </Chips>
        <Input label="Où, quoi (facultatif)" placeholder="Table 4, filet de la table 2…" value={f.objet} onChangeText={objet => setF({ ...f, objet })} maxLength={60} />
        <Input label="Le problème" placeholder="La pince du filet est cassée." value={f.detail} onChangeText={detail => setF({ ...f, detail })} multiline maxLength={500} />
        <Btn label="Signaler" disabled={!f.detail.trim()} onPress={() => onSend(f)} />
      </View>
    </Sheet>
  );
}

type FollowProps = {
  x: Signalement | null;
  onClose: () => void;
  onSave: (statut: SignalStatut, reponse: string) => void;
  onDelete: () => void;
};

function FollowSheet({ x, onClose, onSave, onDelete }: FollowProps) {
  const [st, setSt] = useState<SignalStatut>('ouvert');
  const [rep, setRep] = useState('');
  useEffect(() => {
    if (!x) return;
    setSt(x.statut);
    setRep(x.reponse ?? '');
  }, [x]);
  if (!x) return null;
  const canDelete = x.moi ? x.statut === 'ouvert' : x.gerer;
  return (
    <Sheet visible onClose={onClose} title={nomDe(x)} sub={x.detail}>
      <View style={s.form}>
        {x.gerer && (
          <>
            <Chips>
              {STATUTS.map(k => (
                <Chip key={k} label={STATUT_SIGNAL[k].label} tint={tone[STATUT_SIGNAL[k].tone]} isOn={st === k} onPress={() => setSt(k)} />
              ))}
            </Chips>
            <Input label="Réponse (facultatif)" placeholder="Filet changé, pince commandée…" value={rep} onChangeText={setRep} maxLength={300} />
            <Btn label="Enregistrer" onPress={() => onSave(st, rep)} />
          </>
        )}
        {canDelete && <Btn label="Retirer le signalement" variant="ghost" onPress={onDelete} />}
        {!x.gerer && !canDelete && <Text style={txt.sub}>Pris en charge par l’encadrement.</Text>}
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  list: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3 },
  head: { gap: sp.lg, marginBottom: sp.lg },
  row: { gap: sp.md, alignItems: 'flex-start', paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  tile: { width: 36, height: 36, borderRadius: rad.sm, backgroundColor: C.bgElevated },
  info: { gap: sp.xxs },
  top: { gap: sp.sm },
  reponse: { color: C.textMain },
  form: { gap: sp.md },
});
