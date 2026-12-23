import { Ionicons } from '@expo/vector-icons';
import type { ReactNode } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import { Ball } from '@/components/ui/Badge';
import type { Ecran, Etape } from '@/constants/installation';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { typo } from '@/utils/fmt';

const LOGO = require('@/assets/icon.png');

// One step: what to do, and what the phone shows at that moment, with the ball on the thing to touch.
export function EtapeInstall({ n, e, children }: { n: number; e: Etape; children?: ReactNode }) {
  return (
    <View style={[gs.row, s.step]}>
      <Text style={[txt.fig, s.num]}>{n}</Text>
      <View style={[gs.fill, s.txt]}>
        <Text style={txt.h3}>{typo(e.titre)}</Text>
        <Text style={[txt.sub, txt.para]}>{typo(e.texte)}</Text>
        {children}
        {!!e.ecran && (
          <View style={s.ecran} aria-hidden importantForAccessibility="no-hide-descendants">
            <Dessin e={e.ecran} />
          </View>
        )}
      </View>
    </View>
  );
}

const Ici = ({ children }: { children: ReactNode }) => (
  <View style={[gs.row, s.ici]}>
    {children}
    <View style={s.balle}>
      <Ball size={14} />
    </View>
  </View>
);

function Dessin({ e }: { e: Ecran }) {
  switch (e.type) {
    case 'message':
      return (
        <>
          <Text style={[txt.body, txt.strong]}>{e.titre}</Text>
          {!!e.texte && <Text style={txt.sub}>{e.texte}</Text>}
          <View style={[gs.row, s.choix]}>
            {e.choix.map((c, i) => {
              const label = <Text style={i === e.ici ? s.oui : s.non}>{c}</Text>;
              return i === e.ici ? <Ici key={c}>{label}</Ici> : <View key={c}>{label}</View>;
            })}
          </View>
        </>
      );
    case 'barre':
      return (
        <View style={gs.between}>
          {e.icones.map((nom, i) => {
            const icon = <Ionicons name={nom} size={22} color={i === e.ici ? C.textMain : C.textMuted} />;
            return i === e.ici ? <Ici key={nom}>{icon}</Ici> : <View key={nom}>{icon}</View>;
          })}
        </View>
      );
    case 'liste':
      return (
        <View style={s.liste}>
          {e.lignes.map(({ icone, label }, i) => {
            const ligne = (
              <>
                <Text style={[i === e.ici ? s.oui : s.non, gs.fill]}>{label}</Text>
                <Ionicons name={icone} size={20} color={i === e.ici ? C.textMain : C.textMuted} />
              </>
            );
            return i === e.ici ? (
              <Ici key={label}>{ligne}</Ici>
            ) : (
              <View key={label} style={[gs.row, s.ligne]}>
                {ligne}
              </View>
            );
          })}
        </View>
      );
    case 'reglage':
      return (
        <View style={gs.between}>
          <Text style={[txt.body, gs.fill]}>{e.label}</Text>
          <Ici>
            <View style={s.piste}>
              <View style={s.bouton} />
            </View>
          </Ici>
        </View>
      );
    case 'entete':
      return (
        <View style={[gs.row, s.entete]}>
          <Text style={s.non}>{e.gauche}</Text>
          <Text style={[txt.sub, gs.fill, s.titre]}>{e.titre}</Text>
          <Ici>
            <Text style={s.oui}>{e.droite}</Text>
          </Ici>
        </View>
      );
    case 'accueil':
      return (
        <View style={[gs.row, s.apps]}>
          <View style={s.app} />
          <View style={s.app} />
          <View style={s.appli}>
            {e.icone ? (
              <View style={[gs.center, s.app, s.autre]}>
                <Ionicons name={e.icone} size={30} color={C.white} />
              </View>
            ) : (
              <Image source={LOGO} style={s.app} accessible={false} />
            )}
            <Text style={s.nom}>{e.label}</Text>
            <View style={s.balleApp}>
              <Ball size={14} />
            </View>
          </View>
          <View style={s.app} />
        </View>
      );
  }
}

const s = StyleSheet.create({
  step: { gap: sp.md, alignItems: 'flex-start', padding: sp.lg },
  num: { width: 18, color: C.primary },
  txt: { gap: sp.sm },
  ecran: {
    maxWidth: 340,
    marginTop: sp.xs,
    padding: sp.md,
    gap: sp.xxs,
    borderRadius: rad.md,
    borderWidth: 1,
    borderColor: C.border,
    backgroundColor: C.bgMain,
  },
  ici: { gap: sp.md, paddingHorizontal: 10, paddingVertical: sp.sm, borderRadius: rad.sm, borderWidth: 1.5, borderColor: C.live },
  balle: { position: 'absolute', top: -7, right: -7 },
  choix: { gap: sp.md, justifyContent: 'flex-end', marginTop: sp.sm },
  oui: { color: C.textMain, fontSize: 14, lineHeight: 20, fontWeight: '700' },
  non: { color: C.textMuted, fontSize: 14, lineHeight: 20, fontWeight: '500' },
  entete: { gap: sp.sm },
  titre: { textAlign: 'center' },
  liste: { gap: sp.xs },
  ligne: { gap: sp.md, paddingHorizontal: 11, paddingVertical: sp.sm },
  piste: { width: 40, height: 22, padding: 2, borderRadius: rad.full, backgroundColor: C.action, alignItems: 'flex-end' },
  bouton: { width: 18, height: 18, borderRadius: 9, backgroundColor: C.white },
  apps: { gap: sp.lg, justifyContent: 'center', alignItems: 'flex-start', paddingTop: sp.xs },
  app: { width: 46, height: 46, borderRadius: rad.md, backgroundColor: C.bgElevated },
  autre: { backgroundColor: C.action },
  appli: { alignItems: 'center', gap: sp.xs, minWidth: 62 },
  nom: { color: C.textMain, fontSize: 12, lineHeight: 16 },
  balleApp: { position: 'absolute', top: -6, right: 2 },
});
