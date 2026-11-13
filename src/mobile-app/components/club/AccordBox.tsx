import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Notice } from '@/components/ui/Notice';
import { Toggle } from '@/components/ui/Toggle';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { useSansAccord } from '@/hooks/usePhotos';

type Props = {
  value: boolean;
  onChange: (v: boolean) => void;
  // Players of the match without image rights; absent: the club-wide list (coaching staff) is offered.
  sansAccord?: string[];
};

// Before any photo: the reminder of image rights, and the uploader's confirmation (required by the server).
export function AccordBox({ value, onChange, sansAccord }: Props) {
  const [isList, setList] = useState(false);
  const { liste } = useSansAccord(!sansAccord && isList);
  const noms = sansAccord ?? liste.map(x => `${x.prenom} ${x.nom}${x.refus ? ' (refus)' : ''}`);

  return (
    <View style={s.box}>
      <Notice
        tone="live"
        icon="camera-outline"
        text="Ne publie une photo que si les personnes reconnaissables ont donné leur accord (pour un mineur : ses parents)."
      />
      {sansAccord ? (
        <Text style={[txt.sub, txt.para]}>
          {sansAccord.length ? `Sans accord dans cette rencontre : ${sansAccord.join(', ')}.` : 'Tous les joueurs de la rencontre ont donné leur accord.'}
        </Text>
      ) : (
        <Pressable onPress={() => setList(!isList)} accessibilityRole="button">
          <Text style={[txt.sub, s.link]}>{isList ? 'Masquer la liste' : 'Voir les licenciés sans accord'}</Text>
        </Pressable>
      )}
      {!sansAccord && isList && <Text style={[txt.sub, txt.para]}>{noms.length ? noms.join(', ') : 'Tout le monde a donné son accord.'}</Text>}
      <View style={[gs.row, s.row]}>
        <Text style={[txt.body, gs.fill]}>Les personnes reconnaissables ont donné leur accord</Text>
        <Toggle value={value} label="Accord des personnes reconnaissables" onChange={onChange} />
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  box: { gap: sp.sm, padding: sp.md, borderRadius: rad.md, backgroundColor: C.bgElevated },
  link: { color: C.primary },
  row: { gap: sp.md },
});
