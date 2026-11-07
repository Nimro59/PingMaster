import { useState } from 'react';
import { IconBtn } from '@/components/ui/Btn';
import { Input, type InputProps } from '@/components/ui/Input';
import { C } from '@/constants/theme';

export function MdpInput(props: Omit<InputProps, 'secureTextEntry' | 'right'>) {
  const [isShow, setShow] = useState(false);
  return (
    <Input
      icon="lock-closed-outline"
      autoCapitalize="none"
      autoCorrect={false}
      {...props}
      secureTextEntry={!isShow}
      right={
        <IconBtn
          icon={isShow ? 'eye-off-outline' : 'eye-outline'}
          size={32}
          color={C.textSub}
          bg="transparent"
          border="transparent"
          label={isShow ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}
          onPress={() => setShow(v => !v)}
        />
      }
    />
  );
}
