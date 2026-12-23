// EXPO_PUBLIC_API_URL (local API for web tests) is read in development only: an `eas update` run from a
// terminal where it is still set never ships a local address.
export const API_URL = (__DEV__ && process.env.EXPO_PUBLIC_API_URL) || 'https://pingmaster-api.onrender.com';

export const CLUB = 'J.S. Ouroux TT';

// Web version (iPhone, computer). The printed poster's QR code points to its install page.
export const WEB_URL = 'https://pingmaster-web.onrender.com';
export const INSTALL_URL = `${WEB_URL}/installer`;

// Android APK shared from Google Drive: the EAS link expires after 14 days. A new version put in its place on Drive
// (« Gérer les versions ») keeps the same link. APK_URL downloads at once, without the Drive page; APK_PAGE if it ever fails.
const APK_ID = '1ElX3tyUrn8iFpTKr5H3WRBV5ab3Q6GKr';
export const APK_URL = `https://drive.usercontent.google.com/download?id=${APK_ID}&export=download&confirm=t`;
export const APK_PAGE = `https://drive.google.com/file/d/${APK_ID}/view?usp=sharing`;
// Fingerprint of that very file (PowerShell: Get-FileHash PingMaster.apk), to change with the link.
export const APK_SHA256 = '8398c7f8c4f3a402d731dbd747c3441680140204d333b94cff7b980ad69fb66f';

export const POLL = { chat: 2000, canaux: 10000, live: 3000, tournoi: 15000 } as const;
