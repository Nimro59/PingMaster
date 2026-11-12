// EXPO_PUBLIC_API_URL (local API for web tests) is read in development only: an `eas update` run from a
// terminal where it is still set never ships a local address.
export const API_URL = (__DEV__ && process.env.EXPO_PUBLIC_API_URL) || 'https://pingmaster-api.onrender.com';

export const POLL = { chat: 2000, canaux: 10000, live: 3000, tournoi: 15000 } as const;
