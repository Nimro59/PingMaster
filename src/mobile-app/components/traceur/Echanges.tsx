import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Section } from '@/components/ui/Group';
import { sp, txt } from '@/constants/theme';
import type { Analyse } from '@/hooks/useTraceur';
import type { Coup } from '@/utils/traceur/analyse';
import type { Echange, Fin } from '@/utils/traceur/echanges';
import { plural } from '@/utils/fmt';
import { CAMPS, VueDessus } from './Schemas';

const RAISON: Record<Fin, string> = {
  double: 'La balle rebondit deux fois en face.',
  gagnant: 'Le dernier coup touche la table et ne revient pas.',
  filet: 'Le dernier coup reste dans le filet.',
  dehors: 'Le dernier coup passe la table sans la toucher.',
  camp: 'Le dernier coup retombe dans son propre camp.',
  inconnue: 'La fin de l’échange ne se voit pas assez pour donner un avis.',
};
const DOUTE = {
  bord: 'Un rebond tombe au ras du bord : revois-le image par image.',
  suivi: 'La balle est mal suivie sur la fin : revois-la image par image.',
  seul: 'Un seul coup : un service gagnant, ou une balle rendue entre deux points.',
};

const sec = (e: Echange) => (e.t1 - e.t0).toFixed(1).replace('.', ',');

// Who probably won each rally, and why. An opinion to discuss, never a decision.
export function Echanges({ a, onSel }: { a: Analyse; onSel: (c: Coup) => void }) {
  return (
    <View style={s.wrap}>
      {a.echanges.map(e => (
        <Section
          key={e.n}
          title={e.gagnant ? `Point probable ${CAMPS[e.gagnant]}` : 'Pas d’avis'}
          sub={`${a.echanges.length > 1 ? `Échange ${e.n}, ` : ''}${plural(e.coups.length, 'coup')}, ${sec(e)} s`}
        >
          <View>
            <Text style={txt.body}>{RAISON[e.fin]}</Text>
            {!!e.doute && <Text style={txt.sub}>{DOUTE[e.doute]}</Text>}
          </View>
          <VueDessus
            marques={e.rebonds.map((r, i) => ({ key: i, x: r.x, y: r.y, de: r.de, label: String(i + 1) }))}
          />
          <Btn label="Revoir la fin" variant="secondary" size="sm" onPress={() => onSel(e.coups[e.coups.length - 1])} />
        </Section>
      ))}
      <Text style={[txt.sub, txt.para]}>
        Un avis, pas un arbitrage : sur de vrais matchs filmés à 120 images par seconde, il s’est trompé une fois sur dix.
        Une seule caméra ne voit ni le service qui frôle le filet, ni la balle sur l’arête, ni la main posée sur la table.
      </Text>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { gap: sp.xl },
});
