import { Alert, Platform } from 'react-native';

// react-native-web turns Alert.alert into a no-op, so the web build falls back to the browser dialogs.
const isWeb = Platform.OS === 'web';

export function tell(title: string, msg: string) {
  if (isWeb) window.alert(`${title}\n\n${msg}`);
  else Alert.alert(title, msg);
}

export function ask(title: string, msg: string, ok: string, isDanger = false) {
  if (isWeb) return Promise.resolve(window.confirm(`${title}\n\n${msg}`));
  return new Promise<boolean>(resolve =>
    Alert.alert(
      title,
      msg,
      [
        { text: 'Annuler', style: 'cancel', onPress: () => resolve(false) },
        { text: ok, style: isDanger ? 'destructive' : 'default', onPress: () => resolve(true) },
      ],
      { cancelable: true, onDismiss: () => resolve(false) },
    ),
  );
}
