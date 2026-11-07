import { IconBtn } from '@/components/ui/Btn';
import { Input, type InputProps } from '@/components/ui/Input';
import { C } from '@/constants/theme';

type Props = Omit<InputProps, 'value' | 'onChangeText' | 'right'> & {
  value: string;
  onChangeText: (q: string) => void;
};

export function SearchInput({ value, onChangeText, ...rest }: Props) {
  return (
    <Input
      icon="search"
      autoCorrect={false}
      returnKeyType="search"
      {...rest}
      value={value}
      onChangeText={onChangeText}
      right={
        value ? (
          <IconBtn
            icon="close"
            size={32}
            color={C.textSub}
            bg="transparent"
            border="transparent"
            label="Effacer la recherche"
            onPress={() => onChangeText('')}
          />
        ) : null
      }
    />
  );
}
