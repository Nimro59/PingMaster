// EXPO_PUBLIC_API_URL (local API for web tests) is read in development only: an `eas update` run from a
// terminal where it is still set never ships a local address.
export const API_URL = (__DEV__ && process.env.EXPO_PUBLIC_API_URL) || 'https://pingmaster-api.onrender.com';

// Web version (iPhone, computer). The printed poster's QR code points to its install page.
export const WEB_URL = 'https://pingmaster-web.onrender.com';
export const INSTALL_URL = `${WEB_URL}/installer`;

// Android APK shared from Google Drive: the EAS link expires after 14 days. Empty: the install page sends to the bureau.
export const APK_URL = 'https://drive.google.com/file/d/1ElX3tyUrn8iFpTKr5H3WRBV5ab3Q6GKr/view?usp=sharing';
// Fingerprint of that very file (PowerShell: Get-FileHash PingMaster.apk), to change with the link.
export const APK_SHA256 = '8398c7f8c4f3a402d731dbd747c3441680140204d333b94cff7b980ad69fb66f';

export const POLL = { chat: 2000, canaux: 10000, live: 3000, tournoi: 15000 } as const;
