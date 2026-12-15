export const C = {
  bg: '#0b0b12',
  card: '#15151f',
  card2: '#1c1c28',
  line: '#2a2a3a',
  text: '#f3f3f8',
  dim: '#9a9ab0',
  faint: '#6a6a80',
  accent: '#7c5cff',
  accent2: '#5be0c8',
  ig: '#e1306c',
  icloud: '#4a9eff',
  danger: '#ff5c7c',
  good: '#5be08a',
  warn: '#ffb45c',
};

// Deterministic avatar color from a name.
export function avatarColor(name = '') {
  const palette = ['#7c5cff', '#5be0c8', '#ff8a5c', '#5be08a', '#ff5c9c', '#5ca8ff', '#ffb45c'];
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
  return palette[h % palette.length];
}

export function initials(name = '') {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}
