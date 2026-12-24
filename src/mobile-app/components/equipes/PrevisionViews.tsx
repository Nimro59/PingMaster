import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { AlertesBox } from '@/components/equipes/AlertesBox';
import { duo } from '@/components/equipes/Doubles';
import { quand } from '@/components/equipes/MatchHero';
import { Badge } from '@/components/ui/Badge';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Chip, ChipBar } from '@/components/ui/Chip';
import { List, Section } from '@/components/ui/Group';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import { DISPO } from '@/hooks/useEquipes';
import type { JourneePrevue, JoueurPrevu, LignePrevue, Prevision, RencontrePrevue } from '@/types';
import { ask, tell } from '@/utils/ask';
import { bruleOf } from '@/utils/brulage';
import { cap, nomCourt, plural, ptsLabel } from '@/utils/fmt';

// « Doubles conseillés : Loïc G. et Karim B., Kévin J. et Sarah M. »
function Doubles({ paires, joueurs }: { paires: number[][]; joueurs: { joueur_id: number; prenom: string; nom: string }[] }) {
  if (!paires.length) return null;
  const nom = (id: number) => {
    const j = joueurs.find(x => x.joueur_id === id);
    return j ? nomCourt(j) : '';
  };
  return <Text style={[txt.sub, txt.para]}>Doubles conseillés&nbsp;: {paires.map(p => duo(p, nom)).join(', ')}</Text>;
}

type KeepProps = { isSave: boolean; keep: (rs: RencontrePrevue[]) => Promise<number>; isSeule: boolean };

const jj = (iso: string) => `${iso.slice(8)}/${iso.slice(5, 7)}`;

// What makes a player unusual in this line-up: where he comes from, his answer, what the match costs him.
function notes(j: LignePrevue, numero: number) {
  return [
    j.equipe === null
      ? { t: 'Sans équipe cette saison', c: C.textSub }
      : j.equipe !== numero
        ? { t: `${j.equipe > numero ? 'Monte' : 'Descend'} de l’équipe ${j.equipe}`, c: C.primary }
        : null,
    j.dispo && j.dispo !== 'dispo' ? { t: DISPO[j.dispo].label, c: tone[DISPO[j.dispo].tone].fg } : null,
    j.brule ? { t: `${cap(bruleOf(j))} en ${j.brule} après ce match`, c: C.live } : null,
  ].filter(x => !!x);
}

function Joueur({ j, numero, rang }: { j: LignePrevue; numero: number; rang: number }) {
  const dits = notes(j, numero);
  return (
    <View style={[gs.row, s.joueur]}>
      <Text style={[txt.sub, txt.num, s.rang]}>{rang}</Text>
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {j.prenom} {j.nom}
        </Text>
        {dits.length > 0 && (
          <Text style={txt.sub}>
            {dits.map((d, i) => (
              <Text key={d.t} style={{ color: d.c }}>
                {i ? ', ' : ''}
                {i ? d.t.charAt(0).toLowerCase() + d.t.slice(1) : d.t}
              </Text>
            ))}
          </Text>
        )}
      </View>
      {j.voiture && <Ionicons name="car-outline" size={17} color={C.textSub} accessibilityLabel="Peut conduire" />}
      {j.dispo === 'dispo' && <Ionicons name="checkmark-circle" size={17} color={C.success} accessibilityLabel="Disponible" />}
      <Text style={[txt.sub, txt.num, s.pts]}>{ptsLabel(j.points)}</Text>
    </View>
  );
}

// One match to come: the four players, why these ones, and who to call if one drops out.
function Rencontre({ r, p, isSave, keep, isSeule }: { r: RencontrePrevue; p: Prevision } & KeepProps) {
  const router = useRouter();
  const e = p.equipes.find(x => x.id === r.equipe_id);
  const numero = e?.numero ?? 0;
  const open = () => router.push({ pathname: '/compo/[id]', params: { id: String(r.id) } });
  return (
    <Section
      title={`${e?.nom ?? `Équipe ${numero}`}${e?.division ? `, ${e.division}` : ''}`}
      sub={`${quand(r)}, ${r.domicile ? 'contre' : 'à'} ${r.adversaire}`}
    >
      {!!r.gardee && (
        <Badge
          label={r.gardee === 'publiee' ? 'Composition publiée' : 'Brouillon enregistré'}
          tone={r.gardee === 'publiee' ? 'success' : 'muted'}
        />
      )}
      <List isFull>
        {r.joueurs.map((j, i) => (
          <Joueur key={j.joueur_id} j={j} numero={numero} rang={i + 1} />
        ))}
        {r.manque > 0 && (
          <View style={s.joueur}>
            <Text style={[txt.body, s.manque]}>Il manque {plural(r.manque, 'joueur')}</Text>
          </View>
        )}
      </List>
      <Doubles paires={r.doubles} joueurs={r.joueurs} />
      {r.alertes.some(a => a.niveau === 'alerte') && <AlertesBox alertes={r.alertes} />}
      {r.remplacants.length > 0 && (
        <Text style={[txt.sub, txt.para]}>
          En cas d’absence, appeler {r.remplacants.map(j => `${j.prenom} ${j.nom}`).join(', ')}.
        </Text>
      )}
      {r.gere && (
        <View style={[gs.row, s.acts]}>
          {!r.gardee && !!r.joueurs.length && (
            <Btn
              label="Garder en brouillon"
              size="sm"
              variant={isSeule ? 'primary' : 'secondary'}
              isLoad={isSave}
              style={gs.fill}
              onPress={async () => {
                if (await keep([r])) tell('Brouillon enregistré', 'Personne n’est prévenu tant que tu ne publies pas la composition.');
              }}
            />
          )}
          <Btn label={r.gardee ? 'Ouvrir la composition' : 'Composer moi-même'} size="sm" variant="ghost" style={gs.fill} onPress={open} />
        </View>
      )}
    </Section>
  );
}

export function ParJournee({ p, isSave, keep }: { p: Prevision } & Omit<KeepProps, 'isSeule'>) {
  const [sel, setSel] = useState<number | null>(null);
  const k = p.journees.find(x => x.journee === sel) ?? p.journees[0];
  const libres = k.rencontres.filter(r => r.gere && !r.gardee && r.joueurs.length);

  const keepAll = async () => {
    const msg = `${plural(libres.length, 'composition')} en brouillon pour la journée ${k.journee}. Personne n’est prévenu avant la publication.`;
    if (!(await ask('Garder ces équipes ?', msg, 'Garder'))) return;
    if (await keep(libres)) tell('Brouillons enregistrés', 'Chaque capitaine peut les modifier, puis les publier.');
  };

  return (
    <>
      <ChipBar>
        {p.journees.map(x => (
          <Chip key={x.journee} label={`J${x.journee}, ${jj(x.date)}`} isOn={x === k} isDot={false} onPress={() => setSel(x.journee)} />
        ))}
      </ChipBar>
      <Resume k={k} />
      {k.rencontres.map(r => (
        <Rencontre key={r.id} r={r} p={p} isSave={isSave} keep={keep} isSeule={libres.length === 1} />
      ))}
      {libres.length > 1 && (
        <Btn label={`Garder les ${libres.length} équipes en brouillon`} size="lg" isLoad={isSave} onPress={keepAll} />
      )}
    </>
  );
}

function Resume({ k }: { k: JourneePrevue }) {
  const joueurs = k.rencontres.flatMap(r => r.joueurs);
  const manque = k.rencontres.reduce((n, r) => n + r.manque, 0);
  const sans = joueurs.filter(j => !j.dispo).length;
  return (
    <Text style={[txt.sub, txt.para]}>
      {manque ? (
        <Text style={s.manque}>Il manque {plural(manque, 'joueur')} pour compléter toutes les équipes. </Text>
      ) : (
        'Toutes les équipes sont complètes. '
      )}
      {sans
        ? `${plural(sans, 'joueur prévu n’a', 'joueurs prévus n’ont')} pas encore donné ${sans > 1 ? 'leur' : 'sa'} disponibilité.`
        : 'Tous les joueurs prévus ont répondu.'}
    </Text>
  );
}

// The whole phase at a glance: one line per player, the team planned at each journée.
export function ParJoueur({ p }: { p: Prevision }) {
  const jours = p.journees.map(k => k.journee);
  const groupes = [...new Set(p.joueurs.map(j => `${j.championnat}:${j.equipe ?? ''}`))];
  return (
    <>
      <Text style={[txt.sub, txt.para]}>
        Le numéro de l’équipe prévue à chaque journée. En doré : pas dans son équipe habituelle.
      </Text>
      {groupes.map(g => {
        const list = p.joueurs.filter(j => `${j.championnat}:${j.equipe ?? ''}` === g);
        const { equipe, championnat } = list[0];
        return (
          <Section key={g} title={equipe ? `Équipe ${equipe}${championnat === 'feminin' ? ' féminine' : ''}` : 'Sans équipe habituelle'}>
            <List isFull>
              <View style={[gs.row, s.tete]}>
                <Text style={[txt.sub, gs.fill]}>Matchs prévus</Text>
                {jours.map(n => (
                  <Text key={n} style={[txt.sub, txt.num, s.col]}>
                    J{n}
                  </Text>
                ))}
              </View>
              {list.map(j => (
                <Plan key={j.joueur_id} j={j} jours={jours} />
              ))}
            </List>
          </Section>
        );
      })}
    </>
  );
}

function Plan({ j, jours }: { j: JoueurPrevu; jours: number[] }) {
  const n = Object.keys(j.plan).length;
  const brule = j.brule_fin !== j.brule_en && j.brule_fin && j.equipe && j.brule_fin < j.equipe ? `, sera ${bruleOf(j)} en ${j.brule_fin}` : '';
  return (
    <View
      style={[gs.row, s.plan]}
      accessible
      accessibilityLabel={`${j.prenom} ${j.nom}. ${jours.map(k => `Journée ${k} : ${j.plan[k] ? `équipe ${j.plan[k]}` : 'ne joue pas'}`).join('. ')}`}
    >
      <View style={gs.fill}>
        <Text style={txt.body} numberOfLines={1}>
          {jours.length > 5 ? nomCourt(j) : `${j.prenom} ${j.nom}`}
        </Text>
        <Text style={[txt.sub, txt.num]} numberOfLines={1}>
          {n ? plural(n, 'match') : 'Aucun match'}
          {brule}
        </Text>
      </View>
      {jours.map(k => {
        const e = j.plan[k];
        return (
          <View key={k} style={[gs.center, s.case, !!e && s.pleine, !!e && e !== j.equipe && s.ailleurs]}>
            <Text style={[txt.body, txt.num, !!e && e !== j.equipe && s.or]}>{e ?? ''}</Text>
          </View>
        );
      })}
    </View>
  );
}

// No calendar yet: the starting players of each team and who comes next.
export function Types({ p }: { p: Prevision }) {
  return (
    <>
      <Card>
        <Text style={[txt.sub, txt.para]}>
          Aucune rencontre à venir pour l’instant. Voici les équipes de départ proposées pour la phase {p.types_pour?.phase}, d’après
          les équipes et les points actuels. Le brûlage repart à zéro. Dès que la FFTT publie le calendrier, cette page propose une
          équipe pour chaque rencontre.
        </Text>
      </Card>
      {p.types.map(t => {
        const e = p.equipes.find(x => x.id === t.equipe_id);
        return (
          <Section key={t.equipe_id} title={e?.nom ?? 'Équipe'} sub={e?.division ? `${e.division} pendant la phase ${e.phase}` : undefined}>
            <List isFull>
              {t.titulaires.map((j, i) => (
                <Joueur key={j.joueur_id} j={{ ...j, dispo: null, voiture: false, brule: null }} numero={e?.numero ?? 0} rang={i + 1} />
              ))}
              {t.remplacants.length > 0 && (
                <View style={s.joueur}>
                  <Text style={[txt.sub, txt.para, gs.fill]}>
                    Remplaçants : {t.remplacants.map(j => `${nomCourt(j)} (${ptsLabel(j.points)})`).join(', ')}
                  </Text>
                </View>
              )}
            </List>
            <Doubles paires={t.doubles} joueurs={t.titulaires} />
          </Section>
        );
      })}
    </>
  );
}

const s = StyleSheet.create({
  joueur: { gap: sp.sm, minHeight: 50, paddingHorizontal: sp.lg, paddingVertical: sp.sm, justifyContent: 'center' },
  rang: { width: 14, color: C.textMuted },
  pts: { minWidth: 34, textAlign: 'right' },
  manque: { color: C.danger },
  acts: { gap: sp.sm },
  tete: { gap: sp.xxs, paddingLeft: sp.lg, paddingRight: sp.md, paddingVertical: sp.sm },
  col: { width: 28, textAlign: 'center' },
  plan: { gap: sp.xxs, minHeight: 52, paddingLeft: sp.lg, paddingRight: sp.md, paddingVertical: sp.sm },
  case: { width: 28, height: 28, borderRadius: rad.xs + 2 },
  pleine: { backgroundColor: C.bgElevated },
  ailleurs: { backgroundColor: C.liveMuted },
  or: { color: C.live },
});
