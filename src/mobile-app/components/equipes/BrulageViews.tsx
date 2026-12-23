import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Ouvertes } from '@/components/equipes/Ouvertes';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { Empty } from '@/components/ui/Empty';
import { Fold } from '@/components/ui/Fold';
import { List, Section } from '@/components/ui/Group';
import { SearchInput } from '@/components/ui/SearchInput';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import type { Brulage, BrulageJoueur, MatchJoue } from '@/types';
import { etatLabel, isPerte, matchNote, motifLabel, parEquipe, peutOf, suiteLabel } from '@/utils/brulage';
import { plural, ptsLabel, search } from '@/utils/fmt';

type Props = { b: Brulage; list: BrulageJoueur[]; onPick: (j: BrulageJoueur) => void };

// Every player: the teams still open to him, and where he played at each journée.
export function ParJoueur({ b, list, onPick }: Props) {
  const [q, setQ] = useState('');
  const hits = search(list, q, j => `${j.prenom} ${j.nom}`);
  const toutes = b.equipes.filter(e => e.championnat === list[0]?.championnat).map(e => e.numero);
  return (
    <>
      <SearchInput value={q} onChangeText={setQ} placeholder="Chercher un joueur" />
      {!hits.length && <Empty icon="search" title="Aucun joueur à ce nom" />}
      {!!hits.length &&
        parEquipe(b, hits).map(({ numero, equipe, joueurs }) => (
          <Section
            key={numero ?? 0}
            title={numero ? `Équipe ${numero}` : 'Sans équipe'}
            sub={equipe?.division ?? (numero ? undefined : 'N’ont pas joué dans cette phase')}
          >
            <List isFull>
              {numero !== null && <Jours b={b} />}
              {joueurs.map(j => (
                <Pressable
                  key={j.joueur_id}
                  onPress={() => onPick(j)}
                  accessibilityRole="button"
                  style={({ pressed }) => [s.line, pressed && s.pressed]}
                >
                  <View style={[gs.row, s.top]}>
                    <View style={gs.fill}>
                      <Text style={txt.body} numberOfLines={1}>
                        {j.prenom} {j.nom}
                      </Text>
                      <Text style={txt.sub}>{etatLabel(j, b.seuil)}</Text>
                    </View>
                    <Ouvertes peut={peutOf(j.equipes)} toutes={toutes} sienne={j.equipe} />
                  </View>
                  {!!j.matchs.length && <Cases b={b} j={j} />}
                </Pressable>
              ))}
            </List>
          </Section>
        ))}
    </>
  );
}

const Jours = ({ b }: { b: Brulage }) => (
  <View style={[gs.row, s.jours]}>
    {b.journees.map(k => (
      <Text key={k.journee} style={[txt.sub, txt.num, gs.fill, s.jour]}>
        J{k.journee}
      </Text>
    ))}
  </View>
);

const dit = (m: MatchJoue) => [`Journée ${m.journee}, équipe ${m.numero}`, matchNote(m)].filter(Boolean).join('. ');

function Cases({ b, j }: { b: Brulage; j: BrulageJoueur }) {
  return (
    <View style={[gs.row, s.cases]} accessible accessibilityLabel={j.matchs.map(dit).join('. ')}>
      {b.journees.map(k => {
        const ici = j.matchs.filter(m => m.journee === k.journee);
        return (
          <View key={k.journee} style={[gs.row, gs.fill, s.cases]}>
            {ici.length ? (
              ici.map(m => (
                <View key={m.numero} style={[gs.center, gs.fill, s.case, m.type !== 'feuille' && s.vide, m.prevu && s.prevu]}>
                  <Text style={[txt.body, txt.num, m.type !== 'feuille' && s.pale]}>{m.numero}</Text>
                </View>
              ))
            ) : (
              <View style={[gs.center, gs.fill, s.case, s.rien]}>
                <View style={s.point} />
              </View>
            )}
          </View>
        );
      })}
    </View>
  );
}

// One team: who can still play in it, and who no longer can.
export function ParEquipe({ b, list, onPick }: Props) {
  const equipes = b.equipes.filter(e => e.championnat === list[0]?.championnat);
  const [n, setN] = useState(equipes[0]?.numero ?? 1);
  const e = equipes.find(x => x.numero === n);
  const ici = list.map(j => ({ j, o: j.equipes.find(x => x.numero === n) })).filter(x => !!x.o);
  const tri = (x: BrulageJoueur, y: BrulageJoueur) => Number(y.equipe === n) - Number(x.equipe === n) || (y.points ?? 0) - (x.points ?? 0);
  const oui = ici.filter(x => !x.o?.motif).sort((x, y) => tri(x.j, y.j));
  const non = ici.filter(x => !!x.o?.motif).sort((x, y) => tri(x.j, y.j));
  return (
    <>
      <ChipBar>
        {equipes.map(x => (
          <Chip key={x.id} label={`Équipe ${x.numero}`} isOn={x.numero === n} isDot={false} onPress={() => setN(x.numero)} />
        ))}
      </ChipBar>
      <Section title={plural(oui.length, 'joueur possible', 'joueurs possibles')} sub={`${e?.nom ?? ''}${e?.division ? `, ${e.division}` : ''}`}>
        <List isFull>
          {oui.map(({ j, o }) => (
            <Pressable
              key={j.joueur_id}
              onPress={() => onPick(j)}
              accessibilityRole="button"
              style={({ pressed }) => [gs.row, s.qui, pressed && s.pressed]}
            >
              <View style={gs.fill}>
                <Text style={txt.body} numberOfLines={1}>
                  {j.prenom} {j.nom}
                </Text>
                <Text style={txt.sub}>{j.equipe === n ? 'Son équipe' : j.equipe ? `Équipe ${j.equipe}` : 'Sans équipe'}</Text>
                {!!o && isPerte(o, j) && <Text style={[txt.sub, s.live]}>Un match ici {j.sexe === 'F' ? 'la' : 'le'} brûle : plus possible en équipe {j.equipe}</Text>}
              </View>
              <Text style={[txt.sub, txt.num]}>{ptsLabel(j.points, true)}</Text>
            </Pressable>
          ))}
        </List>
      </Section>
      {non.length > 0 && (
        <List isFull>
          <Fold title={`${plural(non.length, 'joueur')} ne ${non.length > 1 ? 'peuvent' : 'peut'} pas y jouer`}>
            {non.map(({ j, o }) => (
              <View key={j.joueur_id} style={[gs.row, s.non]}>
                <Text style={[txt.sub, s.nonNom]}>
                  {j.prenom} {j.nom}
                </Text>
                <Text style={[txt.sub, gs.fill, s.nonDit]}>{!!o?.motif && motifLabel(o.motif, j, e)}</Text>
              </View>
            ))}
          </Fold>
        </List>
      )}
    </>
  );
}

type SheetProps = { b: Brulage; j: BrulageJoueur | null; onClose: () => void };

// One player: his matches of the phase, then what another match would change, team by team.
export function JoueurSheet({ b, j, onClose }: SheetProps) {
  if (!j) return null;
  const equipes = b.equipes.filter(e => e.championnat === j.championnat);
  return (
    <Sheet visible onClose={onClose} title={`${j.prenom} ${j.nom}`} sub={[ptsLabel(j.points, true), etatLabel(j, b.seuil).toLowerCase()].join(', ')}>
      <View style={s.sheet}>
        <Section title="Un match de plus">
          <List isFull>
            {j.equipes.map(o => (
              <View key={o.numero} style={[gs.row, s.suite]}>
                <Ouvertes peut={o.motif ? [] : [o.numero]} toutes={[o.numero]} sienne={j.equipe} />
                <Text style={[txt.sub, gs.fill, !o.motif && s.main, isPerte(o, j) && s.live]}>
                  {o.motif ? motifLabel(o.motif, j, equipes.find(e => e.numero === o.numero)) : suiteLabel(o, j)}
                </Text>
              </View>
            ))}
          </List>
        </Section>
        {!!j.matchs.length && (
          <Section title="Ses rencontres de la phase">
            <List isFull>
              {j.matchs.map(m => (
                <View key={`${m.journee}-${m.numero}`} style={s.suite}>
                  <Text style={[txt.body, txt.num]}>
                    Journée {m.journee}, équipe {m.numero}
                  </Text>
                  {!!matchNote(m) && <Text style={txt.sub}>{matchNote(m)}</Text>}
                </View>
              ))}
            </List>
          </Section>
        )}
      </View>
    </Sheet>
  );
}

const s = StyleSheet.create({
  line: { gap: sp.sm, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  pressed: { backgroundColor: C.bgElevated },
  top: { gap: sp.md },
  jours: { gap: sp.xs, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  jour: { textAlign: 'center' },
  cases: { gap: sp.xs },
  case: { height: 28, borderRadius: rad.xs + 2, borderWidth: 1, borderColor: C.bgElevated, backgroundColor: C.bgElevated },
  vide: { borderColor: C.border, backgroundColor: 'transparent' },
  prevu: { borderStyle: 'dashed', borderColor: C.textMuted, backgroundColor: 'transparent' },
  rien: { borderColor: 'transparent', backgroundColor: 'transparent' },
  point: { width: 4, height: 4, borderRadius: rad.full, backgroundColor: C.border },
  pale: { color: C.textSub },
  qui: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  live: { color: C.live },
  main: { color: C.textMain },
  non: { gap: sp.md, alignItems: 'flex-start' },
  nonNom: { width: '46%', color: C.textMain },
  nonDit: { textAlign: 'right' },
  sheet: { gap: sp.xl },
  suite: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
});
