import { Ionicons } from '@expo/vector-icons';
import { ReactNode, Ref, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { StyleProp, StyleSheet, Text, TextInput, TextInputProps, View, ViewStyle } from 'react-native';
import { C, motion, rad, sp, txt } from '@/constants/theme';
import type { IconName } from '@/types';

export type InputProps = TextInputProps & {
  ref?: Ref<TextInput>;
  label?: string;
  hint?: string;
  // Replaces the hint, in red, and says how to fix the field.
  err?: string | null;
  // The hint turns green: what is typed is right.
  isOk?: boolean;
  icon?: IconName;
  right?: ReactNode;
  wrapStyle?: StyleProp<ViewStyle>;
};

export function Input({ ref, label, hint, err, isOk, icon, right, wrapStyle, style, multiline, autoFocus, onFocus, onBlur, ...rest }: InputProps) {
  const [isFocus, setFocus] = useState(false);
  const field = useRef<TextInput>(null);
  useImperativeHandle(ref, () => field.current as TextInput, []);

  // A field cannot take the focus while its sheet is still sliding in.
  useEffect(() => {
    if (!autoFocus) return;
    const t = setTimeout(() => field.current?.focus(), motion.slow);
    return () => clearTimeout(t);
  }, [autoFocus]);

  return (
    <View style={wrapStyle}>
      {!!label && <Text style={[txt.caption, s.label]}>{label}</Text>}
      <View style={[s.box, multiline && s.boxMulti, !!err && s.wrong, isFocus && s.focus]}>
        {!!icon && <Ionicons name={icon} size={18} color={isFocus ? C.primary : C.textMuted} />}
        <TextInput
          ref={field}
          accessibilityLabel={label}
          placeholderTextColor={C.textMuted}
          selectionColor={C.primary}
          keyboardAppearance="dark"
          multiline={multiline}
          textAlignVertical={multiline ? 'top' : 'center'}
          {...rest}
          onFocus={e => {
            setFocus(true);
            onFocus?.(e);
          }}
          onBlur={e => {
            setFocus(false);
            onBlur?.(e);
          }}
          style={[s.input, multiline && s.inputMulti, style]}
        />
        {right}
      </View>
      {(!!err || !!hint) && (
        <Text style={[txt.sub, s.hint, isOk && s.good, !!err && s.err]} accessibilityLiveRegion={err ? 'polite' : 'none'}>
          {err || hint}
        </Text>
      )}
    </View>
  );
}

const s = StyleSheet.create({
  label: { marginBottom: 6 },
  hint: { marginTop: sp.xs, marginLeft: sp.xs },
  box: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: sp.sm,
    minHeight: 48,
    paddingHorizontal: sp.md,
    borderRadius: rad.md,
    borderWidth: 1,
    borderColor: C.borderInput,
  },
  boxMulti: { alignItems: 'flex-start', paddingVertical: sp.sm },
  focus: { borderColor: C.borderFocus },
  wrong: { borderColor: C.danger },
  err: { color: C.danger, fontWeight: '500' },
  good: { color: C.success, fontWeight: '500' },
  input: { flex: 1, color: C.textMain, fontSize: 15, fontWeight: '500', paddingVertical: sp.md },
  inputMulti: { minHeight: 110, paddingVertical: sp.xs },
});
