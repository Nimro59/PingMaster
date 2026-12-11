import { useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Segmented, type SegOpt } from '@/components/ui/Segmented';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { CADENCES, tFichier, tReel, useTraceur } from '@/hooks/useTraceur';
import type { Coup } from '@/utils/traceur/analyse';
import type { Pt, Vue } from '@/utils/traceur/camera';
import { dessinerLoupe, dessinerPoints, dessinerRejeu, dessinerTable, dessinerVif } from './dessin';
import { Guide } from './Guide';
import { Resultats } from './Resultats';
import { Scene } from './Scene';

const VUES: SegOpt<Vue>[] = [
  { key: 'cote', label: 'Filmé de côté' },
  { key: 'bout', label: 'Depuis un bout' },
];
const RALENTIS: SegOpt<'8' | '4' | '1'>[] = [
  { key: '8', label: 'Ralenti ×8' },
  { key: '4', label: '×4' },
  { key: '1', label: 'Temps réel' },
];

type Prise = { k: number | 'filet'; p: Pt };

const duree = (sec: number) => (sec < 90 ? `${Math.max(10, Math.round(sec / 5) * 5)} s` : `${Math.round(sec / 60)} min`);

// Web: the analysis itself. The video never leaves the device: frames are read in the browser.
export function Traceur() {
  const router = useRouter();
  const t = useTraceur();
  const { vid, video, res, cam, coins, filet } = t;
  const inp = useRef<HTMLInputElement>(null);
  const [prise, setPrise] = useState<Prise | null>(null);
  const [modeFilet, setModeFilet] = useState(false);
  const [sel, setSel] = useState<number | null>(null);
  const [joue, setJoue] = useState(false);
  const [ralenti, setRalenti] = useState<'8' | '4' | '1'>('8');

  useEffect(() => {
    const v = vid.current;
    if (!v) return;
    const on = () => setJoue(!v.paused);
    v.addEventListener('play', on);
    v.addEventListener('pause', on);
    return () => {
      v.removeEventListener('play', on);
      v.removeEventListener('pause', on);
    };
  }, [vid]);

  const dessiner = useMemo(() => {
    if (t.etape === 'calage')
      return (ctx: CanvasRenderingContext2D, s: number, el: HTMLVideoElement) => {
        const pts = prise && prise.k !== 'filet' ? coins.map((q, i) => (i === prise.k ? prise.p : q)) : coins;
        if (cam && !prise) dessinerTable(ctx, cam, s);
        dessinerPoints(ctx, pts, prise?.k === 'filet' ? prise.p : filet, s);
        if (prise) dessinerLoupe(ctx, el, prise.p, s);
      };
    if (t.etape === 'analyse') return (ctx: CanvasRenderingContext2D, s: number) => dessinerVif(ctx, t.vif.current, s);
    if (t.etape === 'resultat' && res)
      return (ctx: CanvasRenderingContext2D, s: number, el: HTMLVideoElement) =>
        dessinerRejeu(ctx, res, tReel(res.base, el.currentTime), s);
    return undefined;
  }, [t.etape, t.vif, cam, coins, filet, prise, res]);

  const onDown = (p: Pt, s: number) => {
    const pres = (q: Pt) => Math.hypot(q.x - p.x, q.y - p.y) * s < 26;
    if (filet && pres(filet)) return setPrise({ k: 'filet', p: filet });
    const k = coins.findIndex(pres);
    if (k >= 0) return setPrise({ k, p: coins[k] });
    if (coins.length < 4) {
      t.setCoins([...coins, p]);
      return setPrise({ k: coins.length, p });
    }
    if (modeFilet) {
      setModeFilet(false);
      setPrise({ k: 'filet', p });
    }
  };
  const onUp = () => {
    if (!prise) return;
    const k = prise.k;
    if (k === 'filet') t.setFilet(prise.p);
    else t.setCoins(c => c.map((q, i) => (i === k ? prise.p : q)));
    setPrise(null);
  };

  const rate = () => (res ? Math.max(1 / 16, Math.min(16, (res.base.fps * res.base.dt) / Number(ralenti))) : 1);
  const voir = (c: Coup) => {
    const v = vid.current;
    if (!v || !res) return;
    setSel(c.n);
    v.currentTime = Math.max(0, tFichier(res.base, c.t - 0.12));
    v.playbackRate = rate();
    v.play().catch(() => undefined);
  };
  const lecture = () => {
    const v = vid.current;
    if (!v) return;
    if (!v.paused) return v.pause();
    v.playbackRate = rate();
    v.play().catch(() => undefined);
  };
  const pas = (n: number) => {
    const v = vid.current;
    if (!v || !res) return;
    v.pause();
    v.currentTime = Math.max(0, v.currentTime + n * res.base.dt);
  };

  const consigne =
    coins.length < 4
      ? `Touche les 4 coins du plateau de la table, dans l’ordre que tu veux (${coins.length}/4). Fais glisser un point pour l’ajuster.`
      : modeFilet
        ? 'Touche le bord supérieur du filet, à n’importe quel endroit.'
        : 'Vérifie que le cadre bleu suit le bord de la table et que le trait cyan tombe sur le filet.';

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back={router.canGoBack()} caption="Outil du club" title="Analyse vidéo" />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Scene vid={vid} video={video} dessiner={dessiner} onDown={t.etape === 'calage' ? onDown : undefined} onMove={p => prise && setPrise({ ...prise, p })} onUp={onUp} />

        {t.etape === 'choix' && (
          <>
            <Text style={[txt.sub, txt.para]}>
              La vitesse de chaque coup, l’effet estimé et les rebonds sur la table, à partir d’une vidéo filmée au ralenti.
              Tout se calcule sur cet appareil : la vidéo n’est ni envoyée ni enregistrée.
            </Text>
            <Btn label="Choisir une vidéo" icon="film-outline" isLoad={t.isLoad} onPress={() => inp.current?.click()} />
            <input
              ref={inp}
              type="file"
              accept="video/*"
              style={{ display: 'none' }}
              onChange={e => {
                const f = e.target.files?.[0];
                if (f) t.charger(f);
                e.target.value = '';
              }}
            />
            {t.err && <Notice text={t.err} />}
            <Guide />
          </>
        )}

        {t.etape === 'calage' && video && (
          <>
            <View style={s.block}>
              <Text style={txt.h2}>Calage sur la table</Text>
              <Text style={[txt.sub, txt.para]}>{consigne}</Text>
            </View>
            {coins.length === 4 &&
              (cam ? (
                cam.err > 6 && <Notice tone="live" icon="alert-circle-outline" text="Les coins ne collent pas bien entre eux : ajuste-les avec la loupe." />
              ) : (
                <Notice text="Calage impossible : vérifie que les 4 points sont les coins du plateau, et la façon dont la table a été filmée." />
              ))}
            {t.err && <Notice text={t.err} />}
            <Segmented opts={VUES} value={t.vue} onChange={t.setVue} />
            <View style={[gs.row, s.btns]}>
              {coins.length > 0 && (
                <Btn
                  label="Effacer les points"
                  icon="refresh"
                  variant="secondary"
                  size="sm"
                  onPress={() => {
                    t.setCoins([]);
                    t.setFilet(null);
                  }}
                />
              )}
              {coins.length === 4 && (
                <Btn
                  label={filet ? 'Replacer le filet' : 'Haut du filet (plus précis)'}
                  icon="git-commit-outline"
                  variant={modeFilet ? 'primary' : 'secondary'}
                  size="sm"
                  onPress={() => setModeFilet(m => !m)}
                />
              )}
            </View>
            <View style={s.block}>
              <Text style={txt.caption}>Image pour le calage</Text>
              <input
                type="range"
                min={0}
                max={video.duree}
                step={0.01}
                defaultValue={Math.min(0.5, video.duree / 3)}
                onChange={e => {
                  if (vid.current) vid.current.currentTime = Number(e.target.value);
                }}
                style={{ width: '100%', accentColor: C.primary }}
              />
              <Text style={txt.sub}>Choisis une image où toute la table se voit.</Text>
            </View>
            <View style={s.block}>
              <Text style={txt.caption}>Images par seconde au tournage</Text>
              <Chips>
                {CADENCES.map(f => (
                  <Chip key={f} label={String(f)} isOn={t.fps === f} isDot={false} onPress={() => t.setFps(f)} />
                ))}
              </Chips>
              <Text style={[txt.sub, txt.para]}>
                Le fichier indique {Math.round(video.fpsFichier)} images/s.
                {video.fpsFichier < 90 &&
                  ' Si c’est un ralenti enregistré à vitesse normale (iPhone, certains Android), choisis la cadence du ralenti : souvent 240.'}
              </Text>
            </View>
            <Btn label="Lancer l’analyse" icon="analytics-outline" disabled={!cam} onPress={t.lancer} />
            <Text style={s.foot}>
              Environ {duree((video.duree * video.fpsFichier) / 22)} d’analyse : la vidéo défile au ralenti pendant que la
              balle est repérée image par image.
            </Text>
            <Btn label="Changer de vidéo" icon="film-outline" variant="ghost" onPress={t.recommencer} />
          </>
        )}

        {t.etape === 'analyse' && (
          <>
            <View style={s.block}>
              <Text style={txt.h2}>Analyse en cours…</Text>
              <View style={s.barre}>
                <View style={[s.plein, { width: `${Math.round(t.prog * 100)}%` }]} />
              </View>
              <Text style={[txt.sub, txt.para]}>Garde l’écran allumé et cette page ouverte jusqu’à la fin.</Text>
            </View>
            <Btn label="Arrêter" icon="stop-circle-outline" variant="secondary" onPress={t.annuler} />
          </>
        )}

        {t.etape === 'resultat' && res && (
          <>
            <View style={[gs.between, s.ctrl]}>
              <View style={[gs.row, s.btns]}>
                <IconBtn icon="chevron-back" label="Image précédente" onPress={() => pas(-1)} />
                <IconBtn icon={joue ? 'pause' : 'play'} label={joue ? 'Pause' : 'Lecture'} size={48} bg={C.primary} border={C.primary} onPress={lecture} />
                <IconBtn icon="chevron-forward" label="Image suivante" onPress={() => pas(1)} />
              </View>
              <Segmented opts={RALENTIS} value={ralenti} onChange={setRalenti} style={s.ral} />
            </View>
            <Resultats a={res} sel={sel} onSel={voir} />
            <Btn label="Refaire le calage" icon="scan-outline" variant="secondary" onPress={() => t.setEtape('calage')} />
            <Btn label="Analyser une autre vidéo" icon="film-outline" variant="ghost" onPress={t.recommencer} />
          </>
        )}
      </ScrollView>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl, gap: sp.lg },
  block: { gap: sp.sm },
  btns: { gap: sp.sm, flexWrap: 'wrap' },
  ctrl: { gap: sp.md, flexWrap: 'wrap' },
  ral: { flex: 1, minWidth: 220 },
  barre: { height: 6, borderRadius: rad.full, backgroundColor: C.bgElevated, overflow: 'hidden' },
  plein: { height: 6, borderRadius: rad.full, backgroundColor: C.accent },
  foot: { color: C.textMuted, fontSize: 12, lineHeight: 18, textAlign: 'center' },
});
