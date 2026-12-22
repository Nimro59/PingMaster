import { Switch } from 'react-native';
import { C } from '@/constants/theme';
import { isWeb } from '@/utils/web';

type Props = {
  value: boolean;
  onChange?: (v: boolean) => void;
  disabled?: boolean;
  label?: string;
};

// The web switch has its own colour for the thumb when it is on (green by default), unknown to React Native's types.
const web = isWeb ? { activeThumbColor: C.white } : {};

export function Toggle({ value, onChange, disabled, label }: Props) {
  return (
    <Switch
      {...web}
      value={value}
      onValueChange={onChange}
      disabled={disabled}
      accessibilityLabel={label}
      trackColor={{ false: C.border, true: C.action }}
      thumbColor={C.white}
      ios_backgroundColor={C.border}
    />
  );
}
