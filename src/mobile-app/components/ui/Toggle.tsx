import { Switch } from 'react-native';
import { C } from '@/constants/theme';

type Props = {
  value: boolean;
  onChange?: (v: boolean) => void;
  disabled?: boolean;
  label?: string;
};

export function Toggle({ value, onChange, disabled, label }: Props) {
  return (
    <Switch
      value={value}
      onValueChange={onChange}
      disabled={disabled}
      accessibilityLabel={label}
      trackColor={{ false: C.bgElevated, true: C.primary }}
      thumbColor={C.white}
      ios_backgroundColor={C.bgElevated}
    />
  );
}
