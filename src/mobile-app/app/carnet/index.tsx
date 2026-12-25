import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text } from 'react-native';
import { extrait } from '@/components/carnet/CarnetExtrait';
import { TexteSheet } from '@/components/carnet/TexteSheet';
import { Btn } from '@/components/ui/Btn';
import { Card } from '@/components/ui/Card';
import { Loader } from '@/components/ui/Empty';
import { Group, Row, Section } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { PersonRow } from '@/components/ui/PersonRow';
import { Screen } from '@/components/ui/Screen';
import { SearchInput } from '@/components/ui/SearchInput';
import { sp, txt } from '@/constants/theme';
import { useCarnet } from '@/hooks/useCarnet';
import { MAX_MOI } from '@/utils/carnet';
import { search } from '@/utils/fmt';

const MOI = 'Ce que tu travailles, ta routine avant un match, ce que l’entraîneur t’a dit…';

// Private notes: my own game, and the opponents I will meet again.
export default function CarnetScreen() {
  const router = useRouter();
  const { isReady, moi, fiches, saveMoi, save, restore } = useCarnet();
  const [q, setQ] = useState('');
  const [isEdit, setEdit] = useState(false);
  const rows = useMemo(() => search(fiches, q, f => `${f.nom} ${f.club}`), [fiches, q]);

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back title="Mon carnet" sub="Gardé sur cet appareil, pour toi seul" />
      {!isReady ? (
        <Loader />
      ) : (
        <ScrollView contentContainerStyle={s.body} keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
          <Section title="Mon jeu">
            <Pressable onPress={() => setEdit(true)} accessibilityRole="button" accessibilityLabel={`Mon jeu : ${moi || 'à écrire'}`}>
              <Card>
                <Text style={moi ? [txt.body, txt.para] : [txt.sub, txt.para]}>{moi || MOI}</Text>
              </Card>
            </Pressable>
          </Section>

          <Section title="Adversaires">
            {fiches.length > 6 && <SearchInput value={q} onChangeText={setQ} placeholder="Nom ou club" />}
            {!fiches.length && (
              <Text style={[txt.sub, txt.para]}>
                Après un match, écris ce que tu as vu : ses services, ce qui l’a gêné, ce qui t’a surpris. Tu retrouveras ta fiche
                le jour où tu le recroises, avant la rencontre, sur la feuille de match et sur tes parties.
              </Text>
            )}
            <Btn label="Ajouter un adversaire" onPress={() => router.push({ pathname: '/carnet/[id]', params: { id: 'nouveau' } })} />
          </Section>
          {!!rows.length && (
            <Group title={q ? 'Trouvés' : 'Mes fiches'}>
              {rows.map(f => (
                <PersonRow
                  key={f.id}
                  name={f.club ? `${f.nom}, ${f.club}` : f.nom}
                  sub={extrait(f)}
                  onPress={() => router.push({ pathname: '/carnet/[id]', params: { id: f.id } })}
                />
              ))}
            </Group>
          )}
          {!!q && !rows.length && <Text style={txt.sub}>Personne à ce nom dans ton carnet.</Text>}

          <Group title="Garder une copie" sub="Rien n’est envoyé au club : si tu changes de téléphone, emporte ton carnet">
            {(!!fiches.length || !!moi) && (
              <Row icon="download-outline" label="Enregistrer dans un fichier" sub="À ranger où tu veux, ou à t’envoyer" onPress={save} />
            )}
            <Row icon="folder-open-outline" label="Reprendre une copie" sub="Ses fiches s’ajoutent aux tiennes" onPress={restore} />
          </Group>
        </ScrollView>
      )}
      <TexteSheet visible={isEdit} title="Mon jeu" value={moi} placeholder={MOI} max={MAX_MOI} onSave={saveMoi} onClose={() => setEdit(false)} />
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 2, gap: sp.xl },
});
