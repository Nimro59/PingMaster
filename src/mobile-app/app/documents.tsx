import { useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Empty, Loader } from '@/components/ui/Empty';
import { Fab } from '@/components/ui/Fab';
import { Group, Row } from '@/components/ui/Group';
import { Header } from '@/components/ui/Header';
import { Input } from '@/components/ui/Input';
import { pull } from '@/components/ui/Pull';
import { Screen } from '@/components/ui/Screen';
import { Sheet } from '@/components/ui/Sheet';
import { sp, txt } from '@/constants/theme';
import { DOC_CATS, useDocuments } from '@/hooks/useDocs';
import { useSession } from '@/hooks/useSession';
import { useRefresh } from '@/hooks/useStats';
import type { Doc, DocCategorie } from '@/types';
import { tell } from '@/utils/ask';

type Form = { id?: number; titre: string; url: string; categorie: DocCategorie };

const NEW: Form = { titre: '', url: 'https://', categorie: 'club' };
const isUrl = (u: string) => /^https?:\/\/[^\s/$.?#][^\s]*$/i.test(u.trim());

export default function DocumentsScreen() {
  const { club, can } = useSession();
  const { docs, isReady, err, reload, save, remove } = useDocuments();
  const { isRefresh, refresh } = useRefresh(() => reload(true));
  const [form, setForm] = useState<Form | null>(null);
  const isBureau = can('bureau');

  const open = async (d: Doc) => {
    try {
      await Linking.openURL(d.url);
    } catch {
      tell('Lien impossible à ouvrir', d.url);
    }
  };

  const onSave = async () => {
    if (!form) return;
    if (await save({ titre: form.titre.trim(), url: form.url.trim(), categorie: form.categorie }, form.id)) setForm(null);
  };

  return (
    <Screen edges={['top', 'bottom']}>
      <Header back caption={club?.nom ?? 'Club'} title="Documents du club" />
      <ScrollView contentContainerStyle={s.body} refreshControl={pull(isRefresh, refresh)}>
        {!isReady ? (
          <Loader />
        ) : !docs.length ? (
          <Empty
            icon={err ? 'cloud-offline-outline' : 'folder-open-outline'}
            title={err ? 'Chargement impossible' : 'Aucun document pour l’instant.'}
            sub={err ?? (isBureau ? 'Ajoute le règlement, les horaires, les tarifs ou les formulaires avec le bouton +.' : undefined)}
          />
        ) : (
          DOC_CATS.map(c => {
            const list = docs.filter(d => d.categorie === c.key);
            if (!list.length) return null;
            return (
              <Group key={c.key} title={c.label}>
                {list.map(d => (
                  <Row
                    key={d.id}
                    icon={c.key === 'inscription' ? 'document-text-outline' : c.key === 'club' ? 'book-outline' : 'link-outline'}
                    t={c.key === 'inscription' ? 'accent' : 'primary'}
                    label={d.titre}
                    sub={d.url.replace(/^https?:\/\//, '')}
                    onPress={() => (isBureau ? setForm({ ...d }) : open(d))}
                  />
                ))}
              </Group>
            );
          })
        )}
        <Text style={[txt.sub, txt.para, s.note]}>
          Les documents restent en ligne là où le club les range (Drive, site du club…) : l’application ne garde que leur lien.
          {isBureau ? ' Touche un document pour le modifier.' : ''}
        </Text>
      </ScrollView>
      {isBureau && <Fab icon="add" a11y="Ajouter un document" onPress={() => setForm({ ...NEW })} />}
      <Sheet visible={!!form} onClose={() => setForm(null)} title={form?.id ? 'Modifier le document' : 'Nouveau document'}>
        {!!form && (
          <View style={s.form}>
            <Input label="Titre" placeholder="Règlement intérieur" value={form.titre} onChangeText={t => setForm({ ...form, titre: t })} maxLength={120} />
            <Input
              label="Lien"
              icon="link-outline"
              value={form.url}
              onChangeText={t => setForm({ ...form, url: t })}
              autoCapitalize="none"
              keyboardType="url"
              maxLength={500}
              hint="Lien de partage du document (Google Drive, site du club…)."
            />
            <Chips>
              {DOC_CATS.map(c => (
                <Chip key={c.key} label={c.label} isOn={form.categorie === c.key} onPress={() => setForm({ ...form, categorie: c.key })} />
              ))}
            </Chips>
            <Btn label="Enregistrer" icon="checkmark" disabled={!form.titre.trim() || !isUrl(form.url)} onPress={onSave} />
            {!!form.id && (
              <>
                <Btn label="Ouvrir" icon="open-outline" variant="secondary" onPress={() => open(form as Doc)} />
                <Btn
                  label="Retirer"
                  icon="trash-outline"
                  variant="danger"
                  onPress={async () => {
                    await remove(form as Doc);
                    setForm(null);
                  }}
                />
              </>
            )}
          </View>
        )}
      </Sheet>
    </Screen>
  );
}

const s = StyleSheet.create({
  body: { paddingHorizontal: sp.lg, paddingBottom: sp.xxl * 3, gap: sp.xl },
  note: { marginHorizontal: sp.xs },
  form: { gap: sp.md },
});
