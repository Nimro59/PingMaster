import { Alert, Clipboard, Platform, Share, ToastAndroid } from 'react-native';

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

// Without a share sheet (most computer browsers), the link is shown to copy by hand.
export async function shareLink(title: string, url: string) {
  try {
    await Share.share(Platform.OS === 'ios' ? { title, url } : { title, message: url });
  } catch {
    tell(title, url);
  }
}

// React Native's own clipboard: marked as leaving the core one day, but in every installed APK. expo-clipboard, a native module,
// would need a new one.
export async function copyText(text: string, dit = 'Message copié') {
  try {
    if (isWeb) await navigator.clipboard.writeText(text);
    else Clipboard.setString(text);
  } catch {
    return tell('Texte à recopier', text);
  }
  if (Platform.OS === 'android') ToastAndroid.show(dit, ToastAndroid.SHORT);
}

// Web only: the address, ready to paste in another browser.
export async function copyLink(url: string) {
  try {
    await navigator.clipboard.writeText(url);
    tell('Adresse copiée', url);
  } catch {
    tell('Adresse à recopier', url);
  }
}
