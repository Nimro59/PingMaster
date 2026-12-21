import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { AccordBox } from '@/components/club/AccordBox';
import { AddPhotosBtn, PhotoGrid } from '@/components/club/PhotoGrid';
import { CovoitSheet } from '@/components/equipes/CovoitSheet';
import { RencontreSheet } from '@/components/equipes/RencontreSheet';
import { ResultatSheet } from '@/components/equipes/ResultatSheet';
import { PersonRow } from '@/components/seance/PersonRow';
import { Badge } from '@/components/ui/Badge';
import { Btn, IconBtn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Empty, Loader } from '@/components/ui/Empty';
import { Group, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Notice } from '@/components/ui/Notice';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { C, gs, rad, sp, tone, txt } from '@/constants/theme';
import {
  champApi,
  CONVOC,
  gpsUrl,
  lieuLabel,
  rencontreDay,
  RESULTAT,
  routeUrl,
  scoreOf,
  useAnswer,
  useOfficiels,
  useRencontre,
} from '@/hooks/useEquipes';
import { pickPhotos, sendPhotos } from '@/hooks/usePhotos';
import { useSession } from '@/hooks/useSession';
import type { Covoit, IconName, MaConvoc } from '@/types';
import { addToCalendar } from '@/utils/agenda';
import { ask, tell } from '@/utils/ask';
import { dropFile, type Fichier } from '@/utils/fichier';
import { dayLabel, plural, ptsLabel } from '@/utils/fmt';

export default function RencontreScreen() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const rid = Number(id) || 0;
  const { can, club } = useSession();
  const { r, isReady, err, reload } = useRencontre(rid);
  const { officiels } = useOfficiels(can('bureau'));
  const { busy, answer } = useAnswer(() => reload(true));
  const [isRes, setRes] = useState(false);
  const [isEdit, setEdit] = useState(false);
  const [isCar, setCar] = useState(false);
  const [choix, setChoix] = useState<Fichier[]>([]);
  const [accord, setAccord] = useState(false);
  const [envoi, setEnvoi] = useState(0);

  if (!r) {
    return (
      <Screen edges={['top', 'bottom']}>
        <Header back caption="Championnat" title="Rencontre" />
        {!isReady ? <Loader /> : <Empty icon="people-circle-outline" title="Rencontre introuvable" sub={err ?? undefined} />}
      </Screen>
    );
  }

  const d = rencontreDay(r);
  const res = r.resultat ? RESULTAT[r.resultat] : null;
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

  const onDropCar = async (c: Covoit) => {
    if (!(await ask('Retirer ta voiture ?', 'Ses passagers devront trouver une autre place.', 'Retirer', true))) return;
    run(champApi.dropCar(c.id));
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header
        back
        caption={`${r.equipe.nom} · J${r.journee}`}
        title={r.adversaire}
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
          <Info icon="calendar-outline" text={`${dayLabel(d)}${r.heure ? ` à ${r.heure}` : ''}`} />
          <Info icon={r.domicile ? 'home-outline' : 'car-outline'} text={`${lieuLabel(r)}${r.lieu ? ` · ${r.lieu}` : ''}`} />
          {!!r.adresse && <Info icon="location-outline" text={r.adresse} />}
          {!!salle && <Info icon="location-outline" text={`${salle} (salle déclarée à la FFTT)`} />}
          {chezEux?.km != null && <Info icon="speedometer-outline" text={`Environ ${chezEux.km} km à vol d’oiseau`} />}
          {!!r.juge_arbitre && <Info icon="ribbon-outline" text={`Juge-arbitre : ${r.juge_arbitre.nom}`} />}
          {r.statut === 'reportee' && <Notice text="Rencontre reportée : nouvelle date à venir." tone="live" icon="time-outline" />}
          {isExempt && <Notice text="Équipe exempte pour cette journée." tone="muted" icon="pause-circle-outline" />}
          {!isExempt && (!!where || !!gps || isToCome) && (
            <View style={[gs.row, s.acts]}>
              {(!!where || !!gps) && (
                <Btn label="Itinéraire" icon="navigate-outline" variant="secondary" size="sm" onPress={openRoute} />
              )}
              {isToCome && <Btn label="Mon agenda" icon="calendar-outline" variant="secondary" size="sm" onPress={toCalendar} />}
            </View>
          )}
        </Card>

        {!!res && (
          <Card style={[s.result, { borderColor: tone[res.tone].fg }]}>
            <Text style={[s.score, txt.num, { color: tone[res.tone].fg }]}>{scoreOf(r) ?? res.label}</Text>
            {!!scoreOf(r) && <Text style={[txt.body, { color: tone[res.tone].fg }]}>{res.label}</Text>}
            {!!r.officiel && (
              <View>
                <Badge label="Résultat officiel FFTT" tone="primary" icon="checkmark-done-outline" />
              </View>
            )}
            {!!r.compte_rendu && <Text style={[txt.sub, txt.para, s.cr]}>{r.compte_rendu}</Text>}
          </Card>
        )}
        {!!feuille && (
          <Btn
            label="Feuille de match (FFTT)"
            icon="document-text-outline"
            variant="secondary"
            onPress={() => router.push({ pathname: '/public/rencontre/[id]', params: feuille })}
          />
        )}
        {!!r.fftt && !feuille && isToCome && (
          <Btn
            label="Voir l’adversaire (FFTT)"
            icon="podium-outline"
            variant="secondary"
            onPress={() =>
              router.push({
                pathname: '/public/adversaire/[id]',
                params: { id: r.fftt?.equipe ?? '', j: String(r.journee), nom: r.adversaire },
              })
            }
          />
        )}

        {!!r.mes.length && !isPlayed && (
          <Group title={r.mes.length > 1 ? 'Convocations de ta famille' : 'Ma convocation'}>
            {r.mes.map(m => (
              <Convoque key={m.joueur_id} m={m} isBusy={busy === m.joueur_id} onAnswer={st => answer(rid, m.joueur_id, st)} />
            ))}
          </Group>
        )}

        <Section title={`Composition${r.compo.length ? ` · ${r.compo.length}/${r.equipe.nb_joueurs}` : ''}`}>
          {r.compo.length ? (
            <Card pad={0} style={s.box}>
              {r.compo.map((c, i) => (
                <View key={c.joueur_id} style={[gs.row, s.line, i > 0 && s.sep]}>
                  <Text style={[s.pos, txt.num]}>{c.position}</Text>
                  <View style={gs.fill}>
                    <Text style={txt.body} numberOfLines={1}>
                      {c.prenom} {c.nom}
                    </Text>
                    <Text style={[txt.sub, txt.num]}>{ptsLabel(c.points, true)}</Text>
                  </View>
                  {!!c.statut && <Badge label={CONVOC[c.statut].label} tone={CONVOC[c.statut].tone} />}
                </View>
              ))}
            </Card>
          ) : (
            <Text style={txt.sub}>{isExempt ? 'Feuille de l’exempt : à saisir dans la composition.' : 'Pas encore publiée.'}</Text>
          )}
          {r.gere && !r.publiee && !!r.compo.length && !isPlayed && (
            <Notice text="Brouillon : les joueurs ne sont pas encore prévenus." tone="muted" icon="eye-off-outline" />
          )}
          {r.gere && !isPlayed && (
            <Btn
              label={r.compo.length ? 'Modifier la composition' : 'Composer l’équipe'}
              icon="people-outline"
              onPress={() => router.push({ pathname: '/compo/[id]', params: { id: String(rid) } })}
            />
          )}
        </Section>

        {r.covoiturage && !isPlayed && !isExempt && (
          <Section title="Covoiturage">
            {r.covoiturages.map(c => (
              <Card key={c.id} style={s.car}>
                <View style={[gs.row, s.carTop]}>
                  <View style={[gs.center, s.tile]}>
                    <Ionicons name="car-outline" size={18} color={tone.accent.fg} />
                  </View>
                  <View style={gs.fill}>
                    <Text style={txt.body}>{c.moi ? 'Ma voiture' : `Voiture de ${c.conducteur}`}</Text>
                    <Text style={[txt.sub, txt.num]}>
                      {[c.depart_heure ? `départ ${c.depart_heure}` : null, c.depart_lieu, plural(c.libres, 'place libre', 'places libres')]
                        .filter(Boolean)
                        .join(' · ')}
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
                          label={mine.length > 1 ? `Monter · ${m.prenom}` : 'Monter'}
                          size="sm"
                          onPress={() => run(champApi.board(c.id, m.joueur_id))}
                        />
                      ))}
                  {c.passagers
                    .filter(p => p.mien)
                    .map(p => (
                      <Btn
                        key={p.joueur_id}
                        label={c.passagers.filter(x => x.mien).length > 1 ? `Descendre · ${p.nom}` : 'Descendre'}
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
              <Btn label="Je propose ma voiture" icon="car-outline" variant="secondary" onPress={() => setCar(true)} />
            )}
          </Section>
        )}

        {(r.photos.length > 0 || r.photos_ajout) && (
          <Section title={`Photos${r.photos.length ? ` · ${r.photos.length}` : ''}`}>
            <PhotoGrid photos={r.photos} onRemoved={() => reload(true)} />
            {r.photos_ajout && r.photos.length < 30 && (
              <AddPhotosBtn label={r.photos.length ? 'Ajouter des photos' : 'Ajouter les photos de l’équipe'} onPress={addPhotos} />
            )}
          </Section>
        )}

        {r.gere && (
          <View style={s.manage}>
            {!isExempt && r.statut !== 'reportee' && (
              <Btn
                label={r.officiel ? 'Compte rendu' : isPlayed ? 'Corriger le résultat' : 'Saisir le résultat'}
                icon="create-outline"
                variant={isPlayed ? 'secondary' : 'primary'}
                onPress={() => setRes(true)}
              />
            )}
            <Btn label="Modifier la rencontre" icon="calendar-outline" variant="secondary" onPress={() => setEdit(true)} />
            {isPlayed && !r.officiel && <Btn label="Effacer le résultat" icon="refresh" variant="ghost" onPress={onClear} />}
          </View>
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
        sub={`${r.equipe.nom} · J${r.journee} contre ${r.adversaire}`}
      >
        <View style={s.send}>
          <AccordBox value={accord} onChange={setAccord} sansAccord={r.sans_accord ?? []} />
          <Btn
            label={envoi ? `Envoi de la photo ${envoi}/${choix.length}…` : 'Envoyer'}
            icon="cloud-upload-outline"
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

type ConvProps = { m: MaConvoc; isBusy: boolean; onAnswer: (st: 'confirme' | 'decline') => void };

function Convoque({ m, isBusy, onAnswer }: ConvProps) {
  const st = CONVOC[m.statut];
  return (
    <PersonRow
      name={m.prenom}
      sub={st.label}
      right={
        <View style={[gs.row, s.acts]}>
          {m.statut !== 'confirme' && <Btn label="Je serai là" size="sm" isLoad={isBusy} onPress={() => onAnswer('confirme')} />}
          {m.statut !== 'decline' && <Btn label="Absent" size="sm" variant="secondary" onPress={() => onAnswer('decline')} />}
        </View>
      }
    />
  );
}

function Info({ icon, text }: { icon: IconName; text: string }) {
  return (
    <View style={[gs.row, s.info]}>
      <Ionicons name={icon} size={18} color={C.textSub} />
      <Text style={[txt.body, txt.num, gs.fill]}>{text}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  send: { gap: sp.md },
  body: { padding: sp.lg, gap: sp.xl, paddingBottom: sp.xxl * 2 },
  head: { gap: sp.md },
  info: { gap: sp.sm },
  result: { alignItems: 'center', gap: sp.xs, borderWidth: 1 },
  score: { fontSize: 40, fontWeight: '800' },
  cr: { marginTop: sp.sm, textAlign: 'center' },
  box: { overflow: 'hidden' },
  line: { gap: sp.md, paddingHorizontal: sp.lg, paddingVertical: sp.md },
  sep: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: C.border },
  pos: { width: 22, color: C.textMuted, fontSize: 16, fontWeight: '800', textAlign: 'center' },
  car: { gap: sp.md },
  carTop: { gap: sp.md },
  tile: { width: 36, height: 36, borderRadius: rad.sm, backgroundColor: tone.accent.bg },
  acts: { gap: sp.xs, flexWrap: 'wrap' },
  manage: { gap: sp.sm, paddingTop: sp.md, borderTopWidth: 1, borderTopColor: C.divider },
});
