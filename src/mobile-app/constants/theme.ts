import { StyleSheet } from 'react-native';
import { Easing } from 'react-native-reanimated';

// Drawn from the app icon: night blue, the racket's blue and red, the gold ring, the pale ball.
// primary is for text, icons and lines; action for filled buttons (white text stays readable on it).
export const C = {
  bgMain: '#07102B',
  bgCard: '#0F1C40',
  bgElevated: '#1A2A58',
  border: '#2A3C70',
  borderFocus: '#86ACFF',
  borderInput: '#52659F',
  divider: '#182650',
  primary: '#86ACFF',
  primaryMuted: 'rgba(134, 172, 255, 0.16)',
  action: '#2F66DC',
  accent: '#62C8DC',
  accentMuted: 'rgba(98, 200, 220, 0.16)',
  live: '#F3D074',
  liveMuted: 'rgba(243, 208, 116, 0.16)',
  success: '#55CE92',
  successMuted: 'rgba(85, 206, 146, 0.16)',
  danger: '#FF8580',
  dangerMuted: 'rgba(255, 133, 128, 0.16)',
  table: '#2A59A3',
  tableSub: '#D5E2FA',
  tablePress: 'rgba(255, 255, 255, 0.08)',
  ball: '#FEF9E5',
  textMain: '#F6F8FF',
  textSub: '#AAB8DB',
  textMuted: '#8494BF',
  overlay: 'rgba(2, 6, 20, 0.72)',
  shadow: '#010510',
  white: '#FFFFFF',
} as const;

export type Tone = 'primary' | 'accent' | 'live' | 'success' | 'danger' | 'muted';

export const tone: Record<Tone, { fg: string; bg: string }> = {
  primary: { fg: C.primary, bg: C.primaryMuted },
  accent: { fg: C.accent, bg: C.accentMuted },
  live: { fg: C.live, bg: C.liveMuted },
  success: { fg: C.success, bg: C.successMuted },
  danger: { fg: C.danger, bg: C.dangerMuted },
  muted: { fg: C.textSub, bg: C.bgElevated },
};

export const sp = { xxs: 2, xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const;

export const rad = { xs: 4, sm: 8, md: 12, lg: 16, full: 999 } as const;

export const hit = { top: 10, bottom: 10, left: 10, right: 10 };

// Eased timings only: springs overshoot and wobble. `out` decelerates (entries, presses), `inOut` for loops and the ball.
export const motion = {
  fast: 120,
  base: 220,
  slow: 320,
  ball: 560,
  out: Easing.bezier(0.2, 0, 0, 1),
  inOut: Easing.bezier(0.4, 0, 0.2, 1),
} as const;

// Narrow display face for titles, team names and scores. Each weight is a family of its own: never add a fontWeight to
// these styles, Android would fall back to the system font.
export const FONTS = {
  'BarlowCondensed-SemiBold': require('@/assets/fonts/BarlowCondensed-SemiBold.ttf'),
  'BarlowCondensed-Bold': require('@/assets/fonts/BarlowCondensed-Bold.ttf'),
};

export const font = { semi: 'BarlowCondensed-SemiBold', bold: 'BarlowCondensed-Bold' } as const;

export const txt = StyleSheet.create({
  title: { color: C.textMain, fontFamily: font.bold, fontSize: 38, lineHeight: 42 },
  h1: { color: C.textMain, fontFamily: font.bold, fontSize: 30, lineHeight: 34 },
  h2: { color: C.textMain, fontFamily: font.semi, fontSize: 22, lineHeight: 26 },
  h3: { color: C.textMain, fontFamily: font.semi, fontSize: 18, lineHeight: 22 },
  score: { color: C.textMain, fontFamily: font.bold, fontSize: 48, lineHeight: 52, fontVariant: ['tabular-nums'] },
  fig: { color: C.textMain, fontFamily: font.semi, fontSize: 24, lineHeight: 28, fontVariant: ['tabular-nums'] },
  body: { color: C.textMain, fontSize: 15, lineHeight: 21, fontWeight: '500' },
  sub: { color: C.textSub, fontSize: 13, lineHeight: 18 },
  caption: { color: C.textSub, fontSize: 13, lineHeight: 18, fontWeight: '500' },
  strong: { fontWeight: '700' },
  num: { fontVariant: ['tabular-nums'] },
  code: { color: C.textMain, fontSize: 26, fontWeight: '800', letterSpacing: 2, fontVariant: ['tabular-nums'] },
  para: { lineHeight: 20 },
});

export const gs = StyleSheet.create({
  fill: { flex: 1 },
  row: { flexDirection: 'row', alignItems: 'center' },
  between: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  center: { alignItems: 'center', justifyContent: 'center' },
});
