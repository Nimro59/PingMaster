import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Palette } from '@/components/tenue/Palette';
import { Stage, type Face } from '@/components/tenue/Stage';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, ChipBar, Chips } from '@/components/ui/Chip';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Screen } from '@/components/ui/Screen';
import { Toggle } from '@/components/ui/Toggle';
import { gs, sp, txt } from '@/constants/theme';
import { useCreations } from '@/hooks/useCreations';
import { useSession } from '@/hooks/useSession';
import { COLS, MOTIFS, MOTIFS_SHORT, VIERGE, useTenues } from '@/hooks/useVie';
import type { TenueModele } from '@/types';

type Part = 'fond' | 'manches' | 'motif' | 'col' | 'texte' | 'short';
type Maillot = TenueModele['maillot'];
type Short = TenueModele['short'];

const PARTS: { key: Part; label: string }[] = [
  { key: 'fond', label: 'Maillot' },
  { key: 'manches', label: 'Manches' },
  { key: 'motif', label: 'Motif' },
  { key: 'col', label: 'Col' },
  { key: 'texte', label: 'Texte' },
  { key: 'short', label: 'Short' },
];

// Opens a club outfit (id), one of the member's own designs (perso), or a blank one.
export default function StudioScreen() {
  const router = useRouter();
  const { id, perso } = useLocalSearchParams<{ id?: string; perso?: string }>();
  const { can, moi } = useSession();
  const { tenues, save, remove } = useTenues();
  const { creations, garder, jeter } = useCreations();
  const tid = Number(id) || null;
  const tenue = tenues.find(t => t.id === tid) ?? null;
  const creation = creations.find(c => c.id === perso) ?? null;
  const isBureau = can('bureau');

  const [m, setM] = useState<TenueModele>(VIERGE);
  const [nom, setNom] = useState('');
  const [periode, setPeriode] = useState('');
  const [actuelle, setActuelle] = useState(false);
  const [titre, setTitre] = useState('');
  const [face, setFace] = useState<Face>('avant');
  const [part, setPart] = useState<Part>('fond');
  const [floc, setFloc] = useState((moi?.nom ?? '').toUpperCase().slice(0, 12));
  const [num, setNum] = useState('7');
  const [isEdit, setEdit] = useState(!tid);
  const [isSave, setSave] = useState(false);
  const [isKept, setKept] = useState(false);

  useEffect(() => {
    if (!tenue) return;
    setM(tenue.modele);
    setNom(tenue.nom);
    setPeriode(tenue.periode ?? '');
    setActuelle(tenue.actuelle);
  }, [tenue]);

  useEffect(() => {
    if (!creation) return;
    setM(creation.modele);
    setTitre(creation.nom);
  }, [creation]);

  const change = (f: (x: TenueModele) => TenueModele) => {
    setKept(false);
    setM(f);
  };
  const setJ = (p: Partial<Maillot>) => change(x => ({ ...x, maillot: { ...x.maillot, ...p } }));
  const setS = (p: Partial<Short>) => change(x => ({ ...x, short: { ...x.short, ...p } }));
  const j = m.maillot;
  const sh = m.short;

  const pick = (k: Part) => {
    setPart(k);
    if (k === 'texte' || k === 'col') setFace('avant');
  };

  const onSave = async () => {
    setSave(true);
    const t = await save({ nom, periode, actuelle, modele: m }, tid ?? undefined);
    setSave(false);
    if (t && !tid) router.replace({ pathname: '/studio', params: { id: String(t.id) } });
  };
  const onDelete = async () => {
    if (tenue && (await remove(tenue))) router.back();
  };

  const onKeep = async () => {
    const cid = await garder(titre, m, perso);
    if (!cid) return;
    setKept(true);
    router.setParams({ perso: cid });
  };
  const onDrop = async () => {
    if (creation && (await jeter(creation))) router.back();
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        title={tenue?.nom ?? creation?.nom ?? (tid ? 'Tenue' : 'Studio')}
        sub={tenue ? (tenue.periode ?? 'Tenue du club') : creation ? 'Ta création' : 'Dessine une tenue'}
      />
      <ScrollView
        contentContainerStyle={s.body}
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
        showsVerticalScrollIndicator={false}
      >
        <Stage m={m} face={face} onFace={setFace} nom={floc} numero={num} />

        {face === 'dos' && (
          <View style={[gs.row, s.pair]}>
            <Input
              label="Nom dans le dos"
              placeholder="NOM"
              value={floc}
              onChangeText={t => setFloc(t.toUpperCase())}
              maxLength={12}
              autoCapitalize="characters"
              wrapStyle={s.wide}
            />
            <Input
              label="Numéro"
              placeholder="7"
              value={num}
              onChangeText={t => setNum(t.replace(/\D/g, ''))}
              keyboardType="number-pad"
              maxLength={2}
              wrapStyle={gs.fill}
              style={txt.num}
            />
          </View>
        )}

        {!isEdit ? (
          <Btn label={isBureau ? 'Modifier' : 'Essayer d’autres couleurs'} variant="secondary" onPress={() => setEdit(true)} />
        ) : (
          <View style={s.edit}>
            <ChipBar>
              {PARTS.map(p => (
                <Chip key={p.key} label={p.label} isOn={part === p.key} isDot={false} onPress={() => pick(p.key)} />
              ))}
            </ChipBar>
            <Card style={s.form}>
              {part === 'fond' && <Palette label="Couleur du maillot" value={j.fond} onChange={fond => setJ({ fond })} />}
              {part === 'manches' && <Palette label="Couleur des manches" value={j.manches} onChange={manches => setJ({ manches })} />}
              {part === 'motif' && (
                <>
                  <Chips>
                    {MOTIFS.map(x => (
                      <Chip key={x.key} label={x.label} isOn={j.motif === x.key} isDot={false} onPress={() => setJ({ motif: x.key })} />
                    ))}
                  </Chips>
                  {j.motif !== 'uni' && (
                    <Palette
                      label={j.motif === 'degrade' ? 'Couleur du bas' : 'Couleur du motif'}
                      value={j.motif_couleur}
                      onChange={motif_couleur => setJ({ motif_couleur })}
                    />
                  )}
                </>
              )}
              {part === 'col' && (
                <>
                  <Chips>
                    {COLS.map(x => (
                      <Chip key={x.key} label={x.label} isOn={j.col_forme === x.key} isDot={false} onPress={() => setJ({ col_forme: x.key })} />
                    ))}
                  </Chips>
                  <Palette label="Couleur du col" value={j.col} onChange={col => setJ({ col })} />
                </>
              )}
              {part === 'texte' && (
                <>
                  <Input
                    label="Texte sur la poitrine"
                    placeholder="J.S. OUROUX TT"
                    value={j.texte}
                    onChangeText={texte => setJ({ texte })}
                    maxLength={24}
                    autoCapitalize="characters"
                  />
                  <Palette label="Couleur du texte et du dos" value={j.texte_couleur} onChange={texte_couleur => setJ({ texte_couleur })} />
                </>
              )}
              {part === 'short' && (
                <>
                  <Palette label="Couleur du short" value={sh.fond} onChange={fond => setS({ fond })} />
                  <Chips>
                    {MOTIFS_SHORT.map(x => (
                      <Chip key={x.key} label={x.label} isOn={sh.motif === x.key} isDot={false} onPress={() => setS({ motif: x.key })} />
                    ))}
                  </Chips>
                  {sh.motif !== 'uni' && (
                    <Palette label="Couleur du motif" value={sh.motif_couleur} onChange={motif_couleur => setS({ motif_couleur })} />
                  )}
                </>
              )}
            </Card>
          </View>
        )}

        {isEdit && !tid && (
          <Section title="Garder pour toi" sub="Sur cet appareil seulement, dans « Mes créations »">
            <Input label="Nom de la création" placeholder="Ma tenue" value={titre} onChangeText={setTitre} maxLength={40} />
            <Btn
              label={isKept ? 'Création gardée' : creation ? 'Enregistrer' : 'Garder cette création'}
              variant={isBureau ? 'secondary' : 'primary'}
              disabled={!titre.trim() || isKept}
              onPress={onKeep}
            />
            {!!creation && <Btn label="Supprimer" variant="ghost" onPress={onDrop} />}
          </Section>
        )}
        {isEdit && !!tid && !isBureau && (
          <Btn
            label={isKept ? 'Copie gardée dans « Mes créations »' : 'Garder une copie pour moi'}
            disabled={isKept || !tenue}
            onPress={async () => {
              if (tenue && (await garder(`${tenue.nom} (essai)`, m))) setKept(true);
            }}
          />
        )}

        {isBureau && isEdit && (
          <Group title="Galerie du club" sub="Visible par tous les membres, réservé au bureau">
            <View style={s.fiche}>
              <Input label="Nom" placeholder="Tenue 2024" value={nom} onChangeText={setNom} maxLength={60} />
              <Input label="Période (facultatif)" placeholder="Depuis 2024" value={periode} onChangeText={setPeriode} maxLength={40} />
            </View>
            <Row
              icon="star-outline"
              label="Tenue actuelle"
              sub="Affichée en tête de la galerie"
              right={<Toggle value={actuelle} label="Tenue actuelle" onChange={setActuelle} />}
            />
            <View style={s.fiche}>
              <Btn label={tid ? 'Enregistrer la tenue' : 'Ajouter à la galerie'} isLoad={isSave} disabled={!nom.trim()} onPress={onSave} />
              {!!tenue && <Btn label="Supprimer" variant="ghost" onPress={onDelete} />}
            </View>
          </Group>
        )}
        {!isEdit && <Text style={txt.sub}>Le nom et le numéro dans le dos sont un essai, ils ne sont pas enregistrés.</Text>}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  edit: { gap: sp.md },
  form: { gap: sp.lg },
  pair: { gap: sp.md },
  wide: { flex: 2 },
  fiche: { gap: sp.md, padding: sp.lg },
});
