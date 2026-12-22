import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { StatGrid } from '@/components/club/StatTile';
import { Badge } from '@/components/ui/Badge';
import { Empty } from '@/components/ui/Empty';
import { List } from '@/components/ui/Group';
import { Notice } from '@/components/ui/Notice';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { C, font, gs, rad, sp, txt } from '@/constants/theme';
import type { Analyse } from '@/hooks/useTraceur';
import type { Coup, Effet } from '@/utils/traceur/analyse';
import { TABLE } from '@/utils/traceur/camera';
import { SOUS_FILET } from '@/utils/traceur/echanges';
import { Echanges } from './Echanges';
import { COTES, COUL, VueCote, VueDessus } from './Schemas';

type Onglet = 'coups' | 'echanges' | 'table' | 'profil';
const OPTS: SegOpt<Onglet>[] = [
  { key: 'coups', label: 'Coups' },
  { key: 'echanges', label: 'Échanges' },
  { key: 'table', label: 'Rebonds' },
  { key: 'profil', label: 'De profil' },
];

const EFFET: Record<Effet, string> = { lifte: 'Lifté', coupe: 'Coupé', neutre: 'Peu d’effet' };
const FORCE = ['', 'léger', 'moyen', 'fort', 'très fort'];

function detail(c: Coup) {
  const out: string[] = [];
  if (c.effet) {
    out.push(EFFET[c.effet] + (c.force ? ` ${FORCE[c.force]}` : ''));
    if (c.tours !== null && c.effet !== 'neutre') out.push(`environ ${Math.round(Math.abs(c.tours))} tours par seconde`);
  } else out.push('Effet indéterminé');
  if (c.filet !== null) {
    if (c.filet < SOUS_FILET && c.fiab !== 'faible') out.push('dans le filet');
    else out.push(c.filet < 0.01 ? 'au ras du filet' : `${Math.round(c.filet * 100)} cm au-dessus du filet`);
  }
  if (c.rebond) {
    const d = Math.abs(c.rebond.x - TABLE.L / 2);
    out.push(`rebond ${d < 0.45 ? 'court' : d < 0.95 ? 'mi-long' : 'long'}`);
  }
  if (c.fiab === 'moyenne') out.push('mesure moyenne');
  return out.join(', ');
}

function CoupRow({ c, a, isSel, onPress }: { c: Coup; a: Analyse; isSel: boolean; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected: isSel }}
      style={({ pressed }) => [gs.row, s.row, isSel && s.sel, pressed && s.pressed]}
    >
      <View style={[gs.center, s.num, { backgroundColor: COUL[c.cote] }]}>
        <Text style={[s.numTxt, txt.num]}>{c.n}</Text>
      </View>
      <View style={[gs.fill, s.mid]}>
        <Text style={txt.body}>
          {c.service ? 'Service' : 'Coup'} {COTES[c.cote]}
        </Text>
        <Text style={[txt.sub, txt.num]}>{detail(c)}</Text>
        {c.fiab === 'faible' && <Badge label="Mesure incertaine" tone="live" />}
      </View>
      <View style={s.vit}>
        <Text style={[txt.fig, txt.num]}>{c.vitesse ? Math.round(c.vitesse) : '–'}</Text>
        <Text style={txt.sub}>km/h</Text>
      </View>
    </Pressable>
  );
}

export function Resultats({ a, sel, onSel }: { a: Analyse; sel: number | null; onSel: (c: Coup) => void }) {
  const [onglet, setOnglet] = useState<Onglet>('coups');
  const vit = a.coups.map(c => c.vitesse).filter((v): v is number => v !== null);
  const nb = (e: Effet) => String(a.coups.filter(c => c.effet === e).length);
  return (
    <View style={s.wrap}>
      {a.alerte && <Notice tone="live" icon="timer-outline" text={a.alerte} />}
      {a.couv < 0.85 && (
        <Notice
          tone="live"
          icon="alert-circle-outline"
          text={`Le navigateur a sauté ${Math.round((1 - a.couv) * 100)} % des images : mesures moins précises. Ferme les autres applications puis relance l’analyse.`}
        />
      )}
      {a.coups.length ? (
        <>
          <Segmented opts={OPTS} value={onglet} onChange={setOnglet} />
          {onglet === 'coups' && (
            <>
              <StatGrid
                stats={[
                  { label: 'Coups', value: String(a.coups.length) },
                  { label: 'Le plus rapide', value: vit.length ? `${Math.round(Math.max(...vit))} km/h` : '–' },
                  { label: 'Liftés', value: nb('lifte') },
                  { label: 'Coupés', value: nb('coupe') },
                ]}
              />
              <List isFull>
                {a.coups.map(c => (
                  <CoupRow key={c.n} c={c} a={a} isSel={c.n === sel} onPress={() => onSel(c)} />
                ))}
              </List>
            </>
          )}
          {onglet === 'echanges' && <Echanges a={a} onSel={onSel} />}
          {onglet === 'table' && (
            <VueDessus
              marques={a.coups.flatMap(c => (c.rebond ? [{ ...c.rebond, key: c.n, de: c.cote, isOn: c.n === sel }] : []))}
            />
          )}
          {onglet === 'profil' && <VueCote a={a} sel={sel} />}
        </>
      ) : (
        <Empty
          icon="search-outline"
          title="Aucun coup retrouvé"
          sub="La balle n’a pas pu être suivie. Vérifie le calage et la cadence, et que la balle ressort bien du fond."
        />
      )}
      {onglet !== 'echanges' && (
        <Text style={[txt.sub, txt.para]}>
          Mesures estimées avec une seule caméra : la vitesse est juste à quelques pour cent près quand la vidéo est bien
          filmée, l’effet est un ordre de grandeur tiré de la courbe et du rebond.
        </Text>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.lg },
  row: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  sel: { backgroundColor: C.primaryMuted },
  pressed: { backgroundColor: C.bgElevated },
  num: { width: 28, height: 28, borderRadius: rad.full },
  numTxt: { color: C.bgMain, fontFamily: font.bold, fontSize: 16, lineHeight: 20 },
  mid: { gap: sp.xxs, alignItems: 'flex-start' },
  vit: { alignItems: 'flex-end' },
});
