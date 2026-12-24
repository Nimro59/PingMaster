import { useState } from 'react';
import { Image, ScrollView, StyleSheet, Text } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Input } from '@/components/ui/Input';
import { Sheet } from '@/components/ui/Sheet';
import { C, rad, sp, txt } from '@/constants/theme';
import { MAX_MSG } from '@/hooks/useConversation';
import type { Fichier } from '@/utils/fichier';
import { plural } from '@/utils/fmt';

type Props = { photos: Fichier[]; ou: string; onSend: (legende: string) => void; onClose: () => void };

// Photos chosen for a conversation, before they leave: a word to go with them, and the reminder of image rights.
export function PhotoSheet({ photos, ou, onSend, onClose }: Props) {
  const n = photos.length;
  return (
    <Sheet visible={n > 0} onClose={onClose} title={n > 1 ? `${n} photos à envoyer` : 'Photo à envoyer'} sub={ou}>
      {n > 0 && <Contenu key={photos[0].uri} photos={photos} onSend={onSend} />}
    </Sheet>
  );
}

function Contenu({ photos, onSend }: Pick<Props, 'photos' | 'onSend'>) {
  const [legende, setLegende] = useState('');
  return (
    <>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.bande} contentContainerStyle={s.bandeIn}>
        {photos.map(p => (
          <Image key={p.uri} source={{ uri: p.uri }} style={s.photo} />
        ))}
      </ScrollView>
      <Input placeholder="Ajouter un mot (facultatif)" value={legende} onChangeText={setLegende} maxLength={MAX_MSG} />
      <Text style={[txt.sub, txt.para, s.accord]}>
        En envoyant, tu confirmes que les personnes reconnaissables ont donné leur accord (pour un mineur : ses parents).
      </Text>
      <Btn label={photos.length > 1 ? `Envoyer ${plural(photos.length, 'photo')}` : 'Envoyer la photo'} onPress={() => onSend(legende)} />
    </>
  );
}

const s = StyleSheet.create({
  bande: { flexGrow: 0, marginHorizontal: -sp.lg, marginBottom: sp.lg },
  bandeIn: { gap: sp.sm, paddingHorizontal: sp.lg },
  photo: { width: 132, height: 132, borderRadius: rad.md, backgroundColor: C.bgElevated },
  accord: { marginVertical: sp.md },
});
