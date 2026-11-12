import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Palette } from '@/components/tenue/Palette';
import { TenueSvg } from '@/components/tenue/TenueSvg';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, Chips } from '@/components/ui/Chip';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Segmented } from '@/components/ui/Segmented';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, sp, txt } from '@/constants/theme';
import { useSession } from '@/hooks/useSession';
import { COLS, MOTIFS, MOTIFS_SHORT, VIERGE, useTenues } from '@/hooks/useVie';
import type { TenueModele } from '@/types';

type Face = 'avant' | 'dos';
type Part = 'maillot' | 'short';
type Maillot = TenueModele['maillot'];
type Short = TenueModele['short'];

export default function StudioScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id?: string }>();
  const { can, moi } = useSession();
  const { tenues, save, remove } = useTenues();
  const tid = Number(id) || null;
  const tenue = tenues.find(t => t.id === tid) ?? null;
  const isBureau = can('bureau');

  const [m, setM] = useState<TenueModele>(VIERGE);
  const [nom, setNom] = useState('');
  const [periode, setPeriode] = useState('');
  const [actuelle, setActuelle] = useState(false);
  const [face, setFace] = useState<Face>('avant');
  const [part, setPart] = useState<Part>('maillot');
  const [floc, setFloc] = useState((moi?.nom ?? '').toUpperCase().slice(0, 12));
  const [num, setNum] = useState('7');
  const [isEdit, setEdit] = useState(!tid);
  const [isSave, setSave] = useState(false);

  useEffect(() => {
    if (!tenue) return;
    setM(tenue.modele);
    setNom(tenue.nom);
    setPeriode(tenue.periode ?? '');
    setActuelle(tenue.actuelle);
  }, [tenue]);

  const setJ = (p: Partial<Maillot>) => setM(x => ({ ...x, maillot: { ...x.maillot, ...p } }));
  const setS = (p: Partial<Short>) => setM(x => ({ ...x, short: { ...x.short, ...p } }));
  const j = m.maillot;
  const sh = m.short;

  const onSave = async () => {
    setSave(true);
    const t = await save({ nom, periode, actuelle, modele: m }, tid ?? undefined);
    setSave(false);
    if (t && !tid) router.replace({ pathname: '/studio', params: { id: String(t.id) } });
  };

  const onDelete = async () => {
    if (tenue && (await remove(tenue))) router.back();
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={tenue?.periode ?? 'Tenues du club'} title={tenue?.nom ?? (tid ? 'Tenue' : 'Studio')} />
      <ScrollView
        contentContainerStyle={s.body}
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
        showsVerticalScrollIndicator={false}
      >
        <Card style={[gs.center, s.stage]}>
          <TenueSvg m={m} face={face} nom={floc} numero={num} width={250} />
        </Card>
        <Segmented
          opts={[
            { key: 'avant', label: 'De face' },
            { key: 'dos', label: 'De dos' },
          ]}
          value={face}
          onChange={setFace}
        />
        {face === 'dos' && (
          <Card style={s.form}>
            <Text style={txt.caption}>Flocage (aperçu)</Text>
            <View style={[gs.row, s.pair]}>
              <Input
                placeholder="NOM"
                value={floc}
                onChangeText={t => setFloc(t.toUpperCase())}
                maxLength={12}
                autoCapitalize="characters"
                wrapStyle={s.wide}
              />
              <Input
                placeholder="N°"
                value={num}
                onChangeText={t => setNum(t.replace(/\D/g, ''))}
                keyboardType="number-pad"
                maxLength={2}
                wrapStyle={gs.fill}
                style={txt.num}
              />
            </View>
          </Card>
        )}

        {!isEdit ? (
          <Btn label="Essayer d’autres couleurs" icon="color-palette-outline" variant="secondary" onPress={() => setEdit(true)} />
        ) : (
          <Card style={s.form}>
            <Segmented
              opts={[
                { key: 'maillot', label: 'Maillot' },
                { key: 'short', label: 'Short' },
              ]}
              value={part}
              onChange={setPart}
            />
            {part === 'maillot' ? (
              <>
                <Palette label="Couleur principale" value={j.fond} onChange={fond => setJ({ fond })} />
                <Palette label="Manches" value={j.manches} onChange={manches => setJ({ manches })} />
                <Text style={txt.caption}>Motif</Text>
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
                <Text style={txt.caption}>Col</Text>
                <Chips>
                  {COLS.map(x => (
                    <Chip key={x.key} label={x.label} isOn={j.col_forme === x.key} isDot={false} onPress={() => setJ({ col_forme: x.key })} />
                  ))}
                </Chips>
                <Palette label="Couleur du col" value={j.col} onChange={col => setJ({ col })} />
                <Input
                  label="Texte sur la poitrine"
                  placeholder="J.S. OUROUX TT"
                  value={j.texte}
                  onChangeText={texte => setJ({ texte })}
                  maxLength={24}
                  autoCapitalize="characters"
                />
                <Palette label="Couleur du texte et du flocage" value={j.texte_couleur} onChange={texte_couleur => setJ({ texte_couleur })} />
              </>
            ) : (
              <>
                <Palette label="Couleur du short" value={sh.fond} onChange={fond => setS({ fond })} />
                <Text style={txt.caption}>Motif</Text>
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
        )}

        {isBureau ? (
          <Group title="Fiche de la tenue (bureau)">
            <View style={s.fiche}>
              <Input label="Nom" placeholder="Tenue 2024" value={nom} onChangeText={setNom} maxLength={60} />
              <Input label="Période (facultatif)" placeholder="Depuis 2024, 2018-2024…" value={periode} onChangeText={setPeriode} maxLength={40} />
            </View>
            <Row
              icon="star-outline"
              t="success"
              label="Tenue actuelle"
              sub="Affichée en tête de la galerie"
              right={<Toggle value={actuelle} label="Tenue actuelle" onChange={setActuelle} />}
            />
          </Group>
        ) : (
          isEdit && <Notice text="Essai libre : rien n’est enregistré. Seul le bureau ajoute les tenues du club." tone="muted" icon="information-circle-outline" />
        )}
        {isBureau && (
          <Btn label={tid ? 'Enregistrer la tenue' : 'Ajouter à la galerie'} icon="checkmark" size="lg" isLoad={isSave} disabled={!nom.trim()} onPress={onSave} />
        )}
        {isBureau && !!tenue && <Btn label="Supprimer" icon="trash-outline" variant="ghost" onPress={onDelete} />}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  stage: { paddingVertical: sp.xl, backgroundColor: C.bgElevated },
  form: { gap: sp.md },
  pair: { gap: sp.md },
  wide: { flex: 2 },
  fiche: { gap: sp.md, padding: sp.lg },
});
