import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Badge } from '@/components/ui/Badge';
import { Card } from '@/components/ui/Card';
import { Empty } from '@/components/ui/Empty';
import { Notice } from '@/components/ui/Notice';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { C, gs, rad, sp, tone, txt, type Tone } from '@/constants/theme';
import type { Analyse } from '@/hooks/useTraceur';
import type { Coup, Effet } from '@/utils/traceur/analyse';
import { TABLE } from '@/utils/traceur/camera';
import { COTES, COUL, VueCote, VueDessus } from './Schemas';

type Onglet = 'coups' | 'table' | 'profil';
const OPTS: SegOpt<Onglet>[] = [
  { key: 'coups', label: 'Coups' },
  { key: 'table', label: 'Rebonds' },
  { key: 'profil', label: 'Trajectoires' },
];

const EFFET: Record<Effet, { label: string; t: Tone }> = {
  lifte: { label: 'Lifté', t: 'live' },
  coupe: { label: 'Coupé', t: 'primary' },
  neutre: { label: 'Peu d’effet', t: 'muted' },
};
const FORCE = ['', 'léger', 'moyen', 'fort', 'très fort'];

function detail(c: Coup) {
  const out: string[] = [];
  if (c.effet) {
    const e = EFFET[c.effet].label + (c.force ? ` ${FORCE[c.force]}` : '');
    out.push(c.tours !== null && c.effet !== 'neutre' ? `${e} · ≈ ${Math.round(Math.abs(c.tours))} tr/s` : e);
  } else out.push('Effet indéterminé');
  if (c.filet !== null) out.push(c.filet < 0.01 ? 'ras du filet' : `${Math.round(c.filet * 100)} cm au-dessus du filet`);
  if (c.rebond) {
    const d = Math.abs(c.rebond.x - TABLE.L / 2);
    out.push(`rebond ${d < 0.45 ? 'court' : d < 0.95 ? 'mi-long' : 'long'}`);
  }
  return out;
}

function CoupRow({ c, a, isSel, onPress }: { c: Coup; a: Analyse; isSel: boolean; onPress: () => void }) {
  const [ligne1, ...reste] = detail(c);
  return (
    <Card onPress={onPress} pad={sp.md} style={[gs.row, s.row, isSel && s.sel]}>
      <View style={[gs.center, s.num, { backgroundColor: COUL[c.cote] }]}>
        <Text style={[s.numTxt, txt.num]}>{c.n}</Text>
      </View>
      <View style={[gs.fill, s.mid]}>
        <Text style={txt.body} numberOfLines={1}>
          {c.service ? 'Service' : 'Coup'} {COTES[a.cam.vue][c.cote]}
        </Text>
        <Text style={[txt.sub, c.effet && { color: tone[EFFET[c.effet].t].fg }]}>{ligne1}</Text>
        {reste.length > 0 && <Text style={txt.sub}>{reste.join(' · ')}</Text>}
        {c.fiab !== 'bonne' && (
          <Badge label={c.fiab === 'moyenne' ? 'mesure moyenne' : 'mesure incertaine'} tone={c.fiab === 'moyenne' ? 'muted' : 'live'} />
        )}
      </View>
      <View style={s.vit}>
        <Text style={[s.vitNum, txt.num]}>{c.vitesse ? Math.round(c.vitesse) : '–'}</Text>
        <Text style={txt.caption}>km/h</Text>
      </View>
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Card pad={sp.md} style={[gs.fill, s.stat]}>
      <Text style={[s.statNum, txt.num]} numberOfLines={1}>
        {value}
      </Text>
      <Text style={txt.caption} numberOfLines={2}>
        {label}
      </Text>
    </Card>
  );
}

export function Resultats({ a, sel, onSel }: { a: Analyse; sel: number | null; onSel: (c: Coup) => void }) {
  const [onglet, setOnglet] = useState<Onglet>('coups');
  const vit = a.coups.map(c => c.vitesse).filter((v): v is number => v !== null);
  const nb = (e: Effet) => a.coups.filter(c => c.effet === e).length;
  return (
    <View style={s.wrap}>
      <View style={[gs.row, s.stats]}>
        <Stat label="Coups" value={String(a.coups.length)} />
        <Stat label="Plus rapide" value={vit.length ? `${Math.round(Math.max(...vit))} km/h` : '–'} />
        <Stat label="Liftés · coupés" value={`${nb('lifte')} · ${nb('coupe')}`} />
      </View>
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
            <View style={s.list}>
              {a.coups.map(c => (
                <CoupRow key={c.n} c={c} a={a} isSel={c.n === sel} onPress={() => onSel(c)} />
              ))}
            </View>
          )}
          {onglet === 'table' && <VueDessus a={a} sel={sel} />}
          {onglet === 'profil' && <VueCote a={a} sel={sel} />}
        </>
      ) : (
        <Empty
          icon="search-outline"
          title="Aucun coup retrouvé"
          sub="La balle n’a pas pu être suivie. Vérifie le calage et la cadence, et que la balle ressort bien du fond."
        />
      )}
      <Text style={s.foot}>
        Mesures estimées avec une seule caméra : la vitesse est fiable à quelques pour cent quand la vidéo est bien filmée ;
        l’effet est une estimation tirée de la courbe et du rebond (type et ordre de grandeur).
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.md },
  stats: { gap: sp.sm, alignItems: 'stretch' },
  stat: { gap: sp.xs, borderRadius: rad.md },
  statNum: { color: C.textMain, fontSize: 18, fontWeight: '800' },
  list: { gap: sp.sm },
  row: { gap: sp.md, borderRadius: rad.md },
  sel: { borderColor: C.borderFocus },
  num: { width: 28, height: 28, borderRadius: rad.full },
  numTxt: { color: C.bgMain, fontSize: 13, fontWeight: '800' },
  mid: { gap: 2 },
  vit: { alignItems: 'flex-end' },
  vitNum: { color: C.textMain, fontSize: 24, fontWeight: '800', letterSpacing: -0.5 },
  foot: { color: C.textMuted, fontSize: 12, lineHeight: 18, textAlign: 'center' },
});
