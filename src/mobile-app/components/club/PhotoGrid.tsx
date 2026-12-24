import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { FlatList, Image, Modal, Pressable, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { IconBtn } from '@/components/ui/Btn';
import { C, gs, rad, sp, txt } from '@/constants/theme';
import { removePhoto } from '@/hooks/usePhotos';
import type { Photo } from '@/types';

type Props = { photos: Photo[]; onRemoved?: () => void };

// One photo: full width at its own ratio; several: a grid of squares. Tap: full screen, swipe between them.
export function PhotoGrid({ photos, onRemoved }: Props) {
  const [open, setOpen] = useState<number | null>(null);
  if (!photos.length) return null;
  const one = photos.length === 1 ? photos[0] : null;
  const ratio = one?.largeur && one.hauteur ? Math.min(1.6, Math.max(0.75, one.largeur / one.hauteur)) : 4 / 3;

  return (
    <>
      {one ? (
        <Pressable onPress={() => setOpen(0)} accessibilityRole="imagebutton" accessibilityLabel="Voir la photo">
          <Image source={{ uri: one.url }} style={[s.one, { aspectRatio: ratio }]} />
        </Pressable>
      ) : (
        <View style={s.grid}>
          {photos.map((p, i) => (
            <Pressable key={p.id} onPress={() => setOpen(i)} style={s.cell} accessibilityRole="imagebutton" accessibilityLabel={`Voir la photo ${i + 1}`}>
              <Image source={{ uri: p.mini }} style={s.img} />
            </Pressable>
          ))}
        </View>
      )}
      <Viewer photos={photos} start={open} onClose={() => setOpen(null)} onRemoved={onRemoved} />
    </>
  );
}

export type ViewerProps = { photos: Photo[]; start: number | null; onClose: () => void; onRemoved?: () => void };

export function Viewer({ photos, start, onClose, onRemoved }: ViewerProps) {
  const { width, height } = useWindowDimensions();
  const [i, setI] = useState(0);
  const cur = photos[i] ?? photos[0];

  const onDel = async () => {
    if (cur && (await removePhoto(cur))) {
      onClose();
      onRemoved?.();
    }
  };

  return (
    <Modal visible={start !== null} onRequestClose={onClose} animationType="fade" transparent statusBarTranslucent onShow={() => setI(start ?? 0)}>
      <View style={s.back}>
        <FlatList
          data={photos}
          keyExtractor={p => String(p.id)}
          horizontal
          pagingEnabled
          initialScrollIndex={start ?? 0}
          getItemLayout={(_, k) => ({ length: width, offset: width * k, index: k })}
          onMomentumScrollEnd={e => setI(Math.round(e.nativeEvent.contentOffset.x / width))}
          showsHorizontalScrollIndicator={false}
          renderItem={({ item }) => <Image source={{ uri: item.url }} style={{ width, height }} resizeMode="contain" />}
        />
        <SafeAreaView style={s.bar} edges={['top']}>
          <View style={[gs.row, s.top]}>
            {photos.length > 1 && <Text style={[txt.body, txt.num, s.count]}>{`${i + 1} / ${photos.length}`}</Text>}
            <View style={gs.fill} />
            {!!cur?.retirer && <IconBtn icon="trash-outline" label="Retirer la photo" color={C.white} bg={C.overlay} onPress={onDel} />}
            <IconBtn icon="close" label="Fermer" color={C.white} bg={C.overlay} onPress={onClose} />
          </View>
        </SafeAreaView>
      </View>
    </Modal>
  );
}

export function AddPhotosBtn({ label, onPress, isLoad }: { label: string; onPress: () => void; isLoad?: boolean }) {
  return (
    <Pressable onPress={onPress} disabled={isLoad} accessibilityRole="button" style={({ pressed }) => [gs.row, s.add, pressed && s.pressed]}>
      <Ionicons name="images-outline" size={18} color={C.primary} />
      <Text style={[txt.body, s.addTxt]}>{label}</Text>
    </Pressable>
  );
}

const s = StyleSheet.create({
  one: { width: '100%', borderRadius: rad.md, backgroundColor: C.bgElevated },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: sp.xs },
  cell: { width: '49%', aspectRatio: 1 },
  img: { width: '100%', height: '100%', borderRadius: rad.sm, backgroundColor: C.bgElevated },
  back: { flex: 1, backgroundColor: C.bgMain },
  bar: { position: 'absolute', top: 0, left: 0, right: 0 },
  top: { gap: sp.sm, padding: sp.md },
  count: { color: C.white },
  add: { gap: sp.sm, paddingVertical: sp.md, paddingHorizontal: sp.lg, borderRadius: rad.md, borderWidth: 1, borderStyle: 'dashed', borderColor: C.border, justifyContent: 'center' },
  addTxt: { color: C.primary },
  pressed: { backgroundColor: C.bgElevated },
});
