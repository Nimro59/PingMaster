import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { AccordBox } from '@/components/club/AccordBox';
import { CanalRow } from '@/components/club/CanalRow';
import { AddPhotosBtn, PhotoGrid } from '@/components/club/PhotoGrid';
import { CarnetExtrait } from '@/components/carnet/CarnetExtrait';
import { Taches } from '@/components/entraide/Taches';
import { CovoitSheet } from '@/components/equipes/CovoitSheet';
import { campOf, quand } from '@/components/equipes/MatchHero';
import { RencontreSheet } from '@/components/equipes/RencontreSheet';
import { ConvocReponses } from '@/components/equipes/Reponses';
import { ResultatSheet } from '@/components/equipes/ResultatSheet';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, List, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { MatchTable } from '@/components/ui/MatchTable';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, sp, tone, txt } from '@/constants/theme';
import {
  champApi,
  CONVOC,
  gpsUrl,
  rencontreDay,
  RESULTAT,
  routeUrl,
  scoreOf,
  useAnswer,
  useOfficiels,
  useRencontre,
} from '@/hooks/useEquipes';
import { errMsg } from '@/hooks/useApi';
import { useDiscussions } from '@/hooks/useCanaux';
import { titreOf, useListe } from '@/hooks/useEntraide';
import { pickPhotos, sendPhotos } from '@/hooks/usePhotos';
import { useSession } from '@/hooks/useSession';
import type { Covoit, RencontreDetail } from '@/types';
import { addToCalendar } from '@/utils/agenda';
import { ask, tell } from '@/utils/ask';
import { dropFile, saveXlsx, type Fichier } from '@/utils/fichier';
import { isoDay, plural, ptsLabel } from '@/utils/fmt';

export default function RencontreScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const rid = Number(id) || 0;
  const { can, club, moi } = useSession();
  const { r, isReady, err, reload } = useRencontre(rid);
  const discussions = useDiscussions(rid);
  const aide = useListe(r?.domicile && r.issue !== 'exempt' && r.date >= isoDay(new Date()) ? { jour: r.date } : null);
  const { officiels } = useOfficiels(can('bureau'));
  const { busy, answer } = useAnswer(() => reload(true));
  const [isRes, setRes] = useState(false);
  const [isEdit, setEdit] = useState(false);
  const [isCar, setCar] = useState(false);
  const [choix, setChoix] = useState<Fichier[]>([]);
  const [accord, setAccord] = useState(false);
  const [envoi, setEnvoi] = useState(0);
  const [isSheet, setSheet] = useState(false);

  if (!r) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back title="Rencontre" />
        {!isReady ? <Loader /> : <Empty icon="people-circle-outline" title="Rencontre introuvable" sub={err ?? undefined} />}
      </Screen>
    );
  }

  const isPlayed = r.statut === 'jouee';
  const isExempt = r.issue === 'exempt';
  // Away, with no place given: the opponent's hall as declared to the FFTT.
  const chezEux = !r.adresse && !r.lieu ? r.salle : null;
  const salle = chezEux ? [chezEux.nom, chezEux.adresse].filter(Boolean).join(', ') : null;
  const gps = chezEux?.lat != null && chezEux.lon != null ? gpsUrl(chezEux.lat, chezEux.lon) : null;
  const where = r.adresse || r.lieu || salle;
  const feuille = r.fftt?.rencontre ? { id: r.fftt.rencontre, e: r.fftt.equipe } : null;
  const isToCome = !isPlayed && !isExempt && r.statut !== 'reportee';
  const mine = r.mes.filter(m => m.statut !== 'decline');
  const inCar = new Set(r.covoiturages.flatMap(c => c.passagers.map(p => p.joueur_id)));
  const run = async (job: Promise<boolean>) => {
    if (await job) reload(true);
  };

  const openRoute = async () => {
    if (!where && !gps) return;
    try {
      await Linking.openURL(gps ?? routeUrl(where ?? ''));
    } catch {
      tell('Itinéraire', 'Aucune application de cartes n’a pu s’ouvrir.');
    }
  };

  // The hall read from the FFTT stays in the app: nothing of its data is exported.
  const toCalendar = () =>
    addToCalendar(
      {
        id: `rencontre-${rid}`,
        titre: `${r.equipe.nom} – ${r.adversaire}`,
        date: r.date,
        heure: r.heure ?? '',
        lieu: r.adresse || r.lieu || (r.domicile ? [club?.salle_nom, club?.salle_adresse].filter(Boolean).join(', ') : ''),
        description: `Championnat par équipes, journée ${r.journee}`,
      },
      club?.nom ?? '',
    );

  const onClear = async () => {
    if (!(await ask('Effacer le résultat ?', 'La rencontre redevient « prévue ».', 'Effacer', true))) return;
    run(champApi.clearResult(rid));
  };

  const onDelete = async () => {
    if (!(await ask('Supprimer la rencontre ?', 'Sa composition et son covoiturage sont effacés.', 'Supprimer', true))) return;
    if (await champApi.delMatch(rid)) router.back();
  };

  const addPhotos = async () => {
    const list = await pickPhotos(30 - r.photos.length);
    if (!list.length) return;
    setAccord(false);
    setChoix(list);
  };

  const closePhotos = () => {
    choix.forEach(dropFile);
    setChoix([]);
  };

  const onSend = async () => {
    const list = choix;
    await sendPhotos(list, 'rencontre', rid, setEnvoi);
    setEnvoi(0);
    setChoix([]);
    reload(true);
  };

  // The club's own sheet to fill in at the table, with the saved line-up.
  const onSheet = async () => {
    setSheet(true);
    const f = await champApi.sheet(rid);
    try {
      if (f && (await saveXlsx(f.nom, f.contenu))) tell('Feuille de rencontre', `« ${f.nom} » est enregistrée.`);
    } catch (e) {
      tell('Feuille de rencontre', errMsg(e));
    }
    setSheet(false);
  };

  const onDropCar = async (c: Covoit) => {
    if (!(await ask('Retirer ta voiture ?', 'Ses passagers devront trouver une autre place.', 'Retirer', true))) return;
    run(champApi.dropCar(c.id));
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        sub={`Journée ${r.journee}, ${r.domicile ? 'à domicile' : 'à l’extérieur'}`}
        title={isExempt ? 'Exempt' : r.adversaire}
        right={
          !isPlayed && !isExempt ? (
            <IconBtn
              icon="radio-outline"
              label="Diffuser un match de la rencontre"
              onPress={() => router.push({ pathname: '/scoreboard', params: { re: String(rid) } })}
            />
          ) : undefined
        }
      />
      <ScrollView contentContainerStyle={s.body} showsVerticalScrollIndicator={false}>
        <Card style={s.head}>
          {isExempt ? <Text style={txt.h3}>{r.equipe.nom} ne joue pas cette journée.</Text> : <Tableau r={r} />}
          {isToCome && !!r.mes.length && (
            <ConvocReponses mes={r.mes} busy={busy} onAnswer={(jid, st) => answer(rid, jid, st)} />
          )}
          {r.statut === 'reportee' && <Notice text="Rencontre reportée : nouvelle date à venir." tone="live" icon="time-outline" />}
          {!!r.compte_rendu && <Text style={[txt.body, s.para]}>{r.compte_rendu}</Text>}
        </Card>

        {discussions.length > 0 && (
          <Group title="Discussion" sub={isPlayed ? undefined : 'Rendez-vous, covoiturage, imprévu : à écrire ici'}>
            {discussions.map(c => (
              <CanalRow
                key={c.id}
                c={c}
                moi={moi ? `${moi.prenom} ${moi.nom}` : ''}
                onPress={() => router.push({ pathname: '/canal/[id]', params: { id: String(c.id) } })}
              />
            ))}
          </Group>
        )}

        {!isExempt && (
          <Group title="Infos pratiques">
            {(!!where || !!gps) && (
              <Row
                icon="navigate-outline"
                label={(chezEux ? chezEux.nom : r.lieu) || 'Itinéraire'}
                sub={[
                  r.adresse ?? chezEux?.adresse,
                  chezEux?.km == null ? null : `Environ ${chezEux.km} km à vol d’oiseau`,
                  chezEux ? 'Salle déclarée à la FFTT' : null,
                ]
                  .filter(Boolean)
                  .join('. ')}
                onPress={openRoute}
              />
            )}
            {isToCome && <Row icon="calendar-outline" label="Ajouter à mon agenda" onPress={toCalendar} />}
            {!!feuille && (
              <Row
                icon="document-text-outline"
                label="Feuille de match"
                sub="Joueurs, parties et manches (FFTT)"
                onPress={() => router.push({ pathname: '/public/rencontre/[id]', params: feuille })}
              />
            )}
            {!!r.fftt && !feuille && isToCome && (
              <Row
                icon="podium-outline"
                label="L’adversaire"
                sub="Sa place et ses résultats dans la poule (FFTT)"
                onPress={() =>
                  router.push({
                    pathname: '/public/adversaire/[id]',
                    params: { id: r.fftt?.equipe ?? '', j: String(r.journee), nom: r.adversaire },
                  })
                }
              />
            )}
            {!!r.juge_arbitre && <Row icon="ribbon-outline" label={r.juge_arbitre.nom} sub="Juge-arbitre" />}
          </Group>
        )}

        <Section title="Composition" sub={compoSub(r)}>
          {r.compo.length ? (
            <List isFull>
              {r.compo.map(c => (
                <View key={c.joueur_id} style={[gs.row, s.line]}>
                  <Text style={[txt.h3, txt.num, s.pos]}>{c.position}</Text>
                  <View style={gs.fill}>
                    <Text style={txt.body} numberOfLines={1}>
                      {c.prenom} {c.nom}
                    </Text>
                    <Text style={[txt.sub, txt.num]}>{ptsLabel(c.points, true)}</Text>
                  </View>
                  {!!c.statut && (
                    <Text style={[txt.sub, { color: tone[CONVOC[c.statut].tone].fg }]}>{CONVOC[c.statut].label}</Text>
                  )}
                </View>
              ))}
            </List>
          ) : (
            <Text style={txt.sub}>{isExempt ? 'Feuille de l’exempt : à saisir dans la composition.' : 'Pas encore publiée.'}</Text>
          )}
          {r.gere && !r.publiee && !!r.compo.length && !isPlayed && (
            <Notice text="Brouillon : les joueurs ne sont pas encore prévenus." tone="muted" icon="eye-off-outline" />
          )}
          {r.gere && !isPlayed && (
            <Btn
              label={isExempt ? 'Saisir la feuille de l’équipe exempte' : r.compo.length ? 'Modifier la composition' : 'Composer l’équipe'}
              variant={r.compo.length ? 'secondary' : 'primary'}
              onPress={() => router.push({ pathname: '/compo/[id]', params: { id: String(rid) } })}
            />
          )}
          {r.gere && isToCome && r.compo.length > 1 && (
            <Btn
              label="Choisir les doubles"
              variant="secondary"
              onPress={() =>
                router.push({
                  pathname: '/doubles',
                  params: { equipe: String(r.equipe.id), joueurs: r.compo.map(c => c.joueur_id).join() },
                })
              }
            />
          )}
        </Section>

        {isToCome && !isExempt && <CarnetExtrait club={r.adversaire} />}

        {!!aide.liste && (aide.liste.taches.length > 0 || aide.liste.gerer) && (
          <Section title="Qui fait quoi" sub={titreOf(aide.liste).sub}>
            <Taches liste={aide.liste} onChange={aide.put} />
          </Section>
        )}

        {r.covoiturage && !isPlayed && !isExempt && (
          <Section title="Covoiturage">
            {r.covoiturages.map(c => (
              <Card key={c.id} style={s.car}>
                <View style={[gs.row, s.carTop]}>
                  <Ionicons name="car-outline" size={22} color={C.textSub} />
                  <View style={gs.fill}>
                    <Text style={txt.body}>{c.moi ? 'Ma voiture' : `Voiture de ${c.conducteur}`}</Text>
                    <Text style={[txt.sub, txt.num]}>
                      {[c.depart_heure ? `Départ ${c.depart_heure}` : null, c.depart_lieu, plural(c.libres, 'place libre', 'places libres')]
                        .filter(Boolean)
                        .join(', ')}
                    </Text>
                  </View>
                  {!c.moi && !!c.telephone && (
                    <IconBtn
                      icon="call-outline"
                      label={`Appeler ${c.conducteur}`}
                      onPress={() => Linking.openURL(`tel:${(c.telephone ?? '').replace(/[^\d+]/g, '')}`)}
                    />
                  )}
                </View>
                {!!c.commentaire && <Text style={txt.sub}>{c.commentaire}</Text>}
                {!!c.passagers.length && <Text style={txt.body}>{c.passagers.map(p => p.nom).join(', ')}</Text>}
                <View style={[gs.row, s.acts]}>
                  {c.libres > 0 &&
                    mine
                      .filter(m => !inCar.has(m.joueur_id))
                      .map(m => (
                        <Btn
                          key={m.joueur_id}
                          label={mine.length > 1 ? `Monter (${m.prenom})` : 'Monter'}
                          size="sm"
                          onPress={() => run(champApi.board(c.id, m.joueur_id))}
                        />
                      ))}
                  {c.passagers
                    .filter(p => p.mien)
                    .map(p => (
                      <Btn
                        key={p.joueur_id}
                        label={c.passagers.filter(x => x.mien).length > 1 ? `Descendre (${p.nom})` : 'Descendre'}
                        size="sm"
                        variant="secondary"
                        onPress={() => run(champApi.leave(c.id, p.joueur_id))}
                      />
                    ))}
                  {(c.moi || r.gere) && <Btn label="Retirer" size="sm" variant="ghost" onPress={() => onDropCar(c)} />}
                </View>
              </Card>
            ))}
            {!r.covoiturages.some(c => c.moi) && (
              <Btn label="Je propose ma voiture" variant="secondary" onPress={() => setCar(true)} />
            )}
          </Section>
        )}

        {(r.photos.length > 0 || r.photos_ajout) && (
          <Section title="Photos">
            <PhotoGrid photos={r.photos} onRemoved={() => reload(true)} />
            {r.photos_ajout && r.photos.length < 30 && (
              <AddPhotosBtn label={r.photos.length ? 'Ajouter des photos' : 'Ajouter les photos de l’équipe'} onPress={addPhotos} />
            )}
          </Section>
        )}

        {r.gere && (
          <Section title="Gérer la rencontre">
            {!isExempt && r.statut !== 'reportee' && (
              <Btn
                label={r.officiel ? 'Écrire le compte rendu' : isPlayed ? 'Corriger le résultat' : 'Saisir le résultat'}
                variant={isPlayed || rencontreDay(r) > new Date() ? 'secondary' : 'primary'}
                onPress={() => setRes(true)}
              />
            )}
            {!isExempt && (
              <Btn label="Télécharger la feuille à remplir" icon="download-outline" variant="secondary" isLoad={isSheet} onPress={onSheet} />
            )}
            <Btn label="Modifier la rencontre" icon="calendar-outline" variant="secondary" onPress={() => setEdit(true)} />
            {isPlayed && !r.officiel && <Btn label="Effacer le résultat" variant="ghost" onPress={onClear} />}
          </Section>
        )}
      </ScrollView>

      <ResultatSheet
        visible={isRes}
        r={r}
        onSave={async f => {
          const ok = await champApi.result(rid, f);
          if (ok) reload(true);
          return ok;
        }}
        onClose={() => setRes(false)}
      />
      <RencontreSheet
        visible={isEdit}
        r={r}
        equipe={r.equipe.nom}
        isBureau={r.bureau}
        officiels={officiels}
        onSave={async f => {
          const ok = await champApi.editMatch(rid, f);
          if (ok) reload(true);
          return ok;
        }}
        onDelete={r.bureau && !isPlayed ? onDelete : undefined}
        onClose={() => setEdit(false)}
      />
      <Sheet
        visible={choix.length > 0}
        onClose={envoi ? () => {} : closePhotos}
        title={choix.length > 1 ? `${choix.length} photos à envoyer` : '1 photo à envoyer'}
        sub={`${r.equipe.nom} contre ${r.adversaire}, journée ${r.journee}`}
      >
        <View style={s.send}>
          <AccordBox value={accord} onChange={setAccord} sansAccord={r.sans_accord ?? []} />
          <Btn
            label={envoi ? `Envoi de la photo ${envoi}/${choix.length}…` : 'Envoyer'}
            isLoad={envoi > 0}
            disabled={!accord}
            onPress={onSend}
          />
        </View>
      </Sheet>
      <CovoitSheet
        visible={isCar}
        onSave={async f => {
          const ok = await champApi.offerCar(rid, f);
          if (ok) reload(true);
          return ok;
        }}
        onClose={() => setCar(false)}
      />
    </Screen>
  );
}

function compoSub(r: RencontreDetail) {
  if (!r.compo.length) return undefined;
  if (r.resultat === 'forfait_pour') return 'Inscrits sur la feuille : l’adversaire a déclaré forfait';
  if (r.compo_officielle) return 'D’après la feuille officielle, source : FFTT';
  return `${r.compo.length} sur ${r.equipe.nb_joueurs}`;
}

// The two teams on the table: places before the match, score once played.
function Tableau({ r }: { r: RencontreDetail }) {
  const res = r.resultat ? RESULTAT[r.resultat] : null;
  const score = scoreOf(r);
  const nous = campOf(r.equipe.nom, res ? null : r.places.nous, true);
  const eux = campOf(r.adversaire, res ? null : r.places.eux);
  if (score) {
    nous.big = String(r.score_pour);
    eux.big = String(r.score_contre);
  }
  const [a, b] = r.domicile ? [nous, eux] : [eux, nous];
  const [moi, autre] = r.domicile ? (['a', 'b'] as const) : (['b', 'a'] as const);
  const isTodo = r.mes.some(m => m.statut === 'convoque');
  const jour = quand(r);
  return (
    <>
      <MatchTable
        a={a}
        b={b}
        isScore={!!score}
        ball={!res && r.mes.length ? (isTodo ? moi : autre) : null}
        label={`${a.nom} ${a.big ?? ''} contre ${b.nom} ${b.big ?? ''}. ${jour}${res ? `. ${res.label}` : ''}`}
      />
      <View>
        {!!res && <Text style={[txt.h2, { color: tone[res.tone].fg }]}>{res.label}</Text>}
        <Text style={res ? txt.sub : txt.h3}>{jour}</Text>
        {!!r.officiel && <Text style={txt.sub}>Résultat officiel, source : FFTT</Text>}
        {!res && !!r.places.nous?.rang && <Text style={txt.sub}>Places et goal-average (GA) dans la poule, source : FFTT</Text>}
      </View>
    </>
  );
}

const s = StyleSheet.create({
  send: { gap: sp.md },
  body: { paddingHorizontal: sp.lg, paddingTop: sp.xs, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  head: { gap: sp.md, padding: sp.md },
  para: { lineHeight: 22, fontWeight: '400' },
  line: { gap: sp.md, minHeight: 56, paddingHorizontal: sp.lg, paddingVertical: sp.sm },
  pos: { width: 20, color: C.primary, textAlign: 'center' },
  car: { gap: sp.md },
  carTop: { gap: sp.md },
  acts: { gap: sp.sm, flexWrap: 'wrap' },
});
