import { useEffect, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { Btn } from '@/components/ui/Btn';
import { Chip, Chips } from '@/components/ui/Chip';
import { Input } from '@/components/ui/Input';
import { sp, tone, txt } from '@/constants/theme';
import { CHOIX, EQUIPE, LICENCE } from '@/hooks/useReprise';
import type { RepriseForm, TypeLicence } from '@/types';

type Props = {
  value: RepriseForm | null;
  type?: TypeLicence | null; // this season's licence, proposed first
  isBureau?: boolean;
  isLoad: boolean;
  onSave: (f: RepriseForm) => void;
};

const same = (a: RepriseForm | null, b: RepriseForm) =>
  !!a && a.choix === b.choix && a.licence === b.licence && a.equipe === b.equipe && (a.mot ?? '') === (b.mot ?? '');

// Next season: yes, no or not yet; then the licence and, in competition, the team.
export function ReponseForm({ value, type, isBureau, isLoad, onSave }: Props) {
  const [f, setF] = useState<RepriseForm | null>(value);
  useEffect(() => setF(value), [value]);
  const set = (p: Partial<RepriseForm>) => setF(x => ({ choix: 'oui', licence: null, equipe: null, mot: null, ...x, ...p }));

  const pick = (choix: RepriseForm['choix']) =>
    set({ choix, licence: choix === 'non' ? null : (f?.licence ?? (type === 'loisir' || type === 'competition' ? type : null)) });
  const isStay = !!f && f.choix !== 'non';
  const net: RepriseForm | null = f && { ...f, equipe: f.licence === 'competition' ? f.equipe : null, mot: f.mot?.trim() || null };
  const isOk = !!net && (net.choix !== 'oui' || (!!net.licence && (net.licence === 'loisir' || !!net.equipe)));

  return (
    <View style={s.form}>
      <Chips>
        {CHOIX.map(c => (
          <Chip key={c.key} label={isBureau && c.key === 'hesite' ? 'Hésite' : c.label} tint={tone[c.t]} isOn={f?.choix === c.key} onPress={() => pick(c.key)} />
        ))}
      </Chips>
      {isStay && (
        <View style={s.q}>
          <Text style={txt.body}>Avec quelle licence ?</Text>
          <Chips>
            {LICENCE.map(l => (
              <Chip key={l.key} label={l.label} isDot={false} isOn={f.licence === l.key} onPress={() => set({ licence: l.key })} />
            ))}
          </Chips>
        </View>
      )}
      {isStay && f.licence === 'competition' && (
        <View style={s.q}>
          <Text style={txt.body}>Jouer en équipe ?</Text>
          <Chips>
            {EQUIPE.map(e => (
              <Chip key={e.key} label={e.label} isDot={false} isOn={f.equipe === e.key} onPress={() => set({ equipe: e.key })} />
            ))}
          </Chips>
        </View>
      )}
      {!!f && (
        <Input
          placeholder="Un mot pour le bureau (facultatif)"
          value={f.mot ?? ''}
          onChangeText={mot => set({ mot })}
          maxLength={200}
        />
      )}
      {!!net && !same(value, net) && <Btn label="Enregistrer" isLoad={isLoad} disabled={!isOk} onPress={() => onSave(net)} />}
    </View>
  );
}

const s = StyleSheet.create({
  form: { gap: sp.lg },
  q: { gap: sp.sm },
});
