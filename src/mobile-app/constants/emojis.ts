// Same list as the server (messagerie.REACTIONS), which refuses any other. The first ones are one tap away.
export const RAPIDES = ['👍', '❤️', '😂', '😮', '😢', '🙏'] as const;

export const EMOJIS = [
  ...RAPIDES,
  ...['👏', '🔥', '🏓', '🏆', '💪', '🎉', '✅', '❌', '👎', '🤔', '😅', '😍', '🙌', '👌', '😡', '🤝', '🍻', '🚗'],
];
