import { getDocumentAsync, type DocumentPickerAsset } from 'expo-document-picker';
import { Directory, File as FsFile } from 'expo-file-system';
import { Platform, Share } from 'react-native';
import { fail } from '@/hooks/useApi';

export type Fichier = DocumentPickerAsset;

const MAX_OCTETS = 1_000_000;
const DOSSIER = 'Enregistrement impossible dans ce dossier : choisis-en un autre.';
const XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
const TROP_GROS = 'Fichier trop volumineux (1 Mo au maximum).';

// Any type: Android greys out some CSV files behind a MIME filter, and the server reads the format from the content.
// The cache copy gives Android a file:// URI of known size, sent as Content-Length (required by the server).
// On web, a cancel may never resolve: callers set their loading state only once a file comes back.
export async function pickFile(): Promise<Fichier | null> {
  const res = await getDocumentAsync({ type: '*/*', copyToCacheDirectory: true, base64: false, multiple: false });
  const a = res.canceled ? null : res.assets[0];
  if (!a) return null;
  if (a.size !== undefined && a.size > MAX_OCTETS) {
    dropFile(a);
    throw fail(TROP_GROS, 413);
  }
  return a;
}

export const readText = (a: Fichier) => (a.file ? a.file.text() : new FsFile(a.uri).text());

// The cache copy is the whole club file (RGPD): removed as soon as it is no longer needed.
export function dropFile(a: Fichier | null) {
  if (!a || Platform.OS === 'web') return;
  try {
    const f = new FsFile(a.uri);
    if (f.exists) f.delete();
  } catch {
    // Already cleared by the system: nothing left to remove.
  }
}

export function toForm(a: Fichier) {
  const form = new FormData();
  if (a.file) {
    form.append('fichier', a.file, a.name);
  } else {
    // React Native's FormData reads a file part from { uri, name, type }; the DOM typing only knows Blob.
    const part = { uri: a.uri, name: a.name, type: a.mimeType ?? 'application/octet-stream' };
    form.append('fichier', part as unknown as Blob);
  }
  return form;
}

function download(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

const isCancel = (e: unknown) => String(e).toLowerCase().includes('cancel');

// A spreadsheet received in base64, saved where the user chooses; false when they cancel.
export async function saveXlsx(name: string, b64: string): Promise<boolean> {
  if (Platform.OS === 'web') {
    download(name, new Blob([Uint8Array.from(atob(b64), c => c.charCodeAt(0))], { type: XLSX }));
    return true;
  }
  try {
    const dir = await Directory.pickDirectoryAsync();
    dir.createFile(name, XLSX).write(b64, { encoding: 'base64' });
  } catch (e) {
    if (isCancel(e)) return false;
    throw fail(DOSSIER, 0);
  }
  return true;
}

// Android: the user picks the folder (Downloads, Drive…). Without the folder picker, the system share sheet, except
// for a file that must not end up in a chat (isPrivate). Web: a browser download. false when the user cancels.
export async function saveText(name: string, text: string, mime = 'text/csv', isPrivate = false): Promise<boolean> {
  if (Platform.OS === 'web') {
    download(name, new Blob([text], { type: mime }));
    return true;
  }
  try {
    const dir = await Directory.pickDirectoryAsync();
    dir.createFile(name, mime).write(text);
  } catch (e) {
    if (isCancel(e)) return false;
    if (isPrivate) throw fail(DOSSIER, 0);
    await Share.share({ title: name, message: text });
  }
  return true;
}
