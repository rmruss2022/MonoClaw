// Typed client for the rolodex / Contacts backend.
// Auth: POST /api/login -> { ok, token }. We send the token on every
// request as `Authorization: Bearer <token>` (the backend accepts either
// that header or the web `rolo_sess` cookie).
import * as SecureStore from 'expo-secure-store';

export const API_BASE = 'https://rolodex.bedrock.casa';
const TOKEN_KEY = 'rolo_token';
const EMAIL_KEY = 'rolo_email';

let TOKEN: string | null = null;

export async function loadToken(): Promise<string | null> {
  if (TOKEN) return TOKEN;
  try {
    TOKEN = await SecureStore.getItemAsync(TOKEN_KEY);
  } catch {
    TOKEN = null;
  }
  return TOKEN;
}

export async function getEmail(): Promise<string | null> {
  try {
    return await SecureStore.getItemAsync(EMAIL_KEY);
  } catch {
    return null;
  }
}

async function setToken(tok: string | null, email?: string) {
  TOKEN = tok;
  try {
    if (tok) await SecureStore.setItemAsync(TOKEN_KEY, tok);
    else await SecureStore.deleteItemAsync(TOKEN_KEY);
    if (email) await SecureStore.setItemAsync(EMAIL_KEY, email);
    if (!tok) await SecureStore.deleteItemAsync(EMAIL_KEY);
  } catch {
    /* non-fatal */
  }
}

export class AuthError extends Error {}

async function req<T = any>(
  path: string,
  opts: { method?: string; body?: any } = {}
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
  if (TOKEN) headers['Authorization'] = `Bearer ${TOKEN}`;
  const res = await fetch(API_BASE + path, {
    method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'),
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401) {
    await setToken(null);
    throw new AuthError('Session expired — please sign in again.');
  }
  const text = await res.text();
  let json: any = {};
  try {
    json = text ? JSON.parse(text) : {};
  } catch {
    json = { raw: text };
  }
  if (!res.ok) {
    throw new Error(json?.error || `Request failed (${res.status})`);
  }
  return json as T;
}

// ---------- auth ----------
export async function login(email: string, password: string) {
  const j = await req<{ ok: boolean; token: string }>('/api/login', {
    body: { email, password },
  });
  if (!j.token) throw new Error('No token returned.');
  await setToken(j.token, email.trim().toLowerCase());
  return j;
}

export async function signup(email: string, password: string) {
  const j = await req<{ ok: boolean; token: string }>('/api/signup', {
    body: { email, password },
  });
  if (!j.token) throw new Error('No token returned.');
  await setToken(j.token, email.trim().toLowerCase());
  return j;
}

export async function logout() {
  try {
    await req('/api/logout', { body: {} });
  } catch {
    /* ignore */
  }
  await setToken(null);
}

export function isAuthed() {
  return !!TOKEN;
}

// ---------- types ----------
export type Contact = {
  id: number;
  name: string;
  company?: string;
  title?: string;
  category?: string;
  phone?: string;
  email?: string;
  location?: string;
  instagram?: string;
  notes?: string;
  how_met?: string;
  tags?: string;
  priority?: number;
  last_contacted?: string | null;
  met_date?: string | null;
  days_since_contact?: number | null;
  reach_out?: number;
  reach_reason?: string;
};

export type Staged = {
  id: number;
  name: string;
  company?: string;
  title?: string;
  category?: string;
  phone?: string;
  email?: string;
  location?: string;
  instagram?: string;
  notes?: string;
  source?: string; // 'icloud' | 'instagram'
  status?: string;
};

export type Profile = {
  owner: string;
  name?: string;
  headline?: string;
  bio?: string;
  services?: string;
  interests?: string;
  location?: string;
  instagram?: string;
  website?: string;
  visible?: number;
};

// ---------- reads ----------
export function listContacts(q = '', category = '', filter = '') {
  const u = new URLSearchParams({ q, category, filter });
  return req<{ contacts: Contact[] }>(`/api/contacts?${u.toString()}`).then(
    (j) => j.contacts || []
  );
}

export function getContact(id: number) {
  return req<Contact>(`/api/contacts/${id}`);
}

export function listStaged(status = 'new', q = '') {
  const u = new URLSearchParams({ status, q });
  return req<{ staged: Staged[]; counts: Record<string, number> }>(
    `/api/staged?${u.toString()}`
  );
}

export function getStats() {
  return req<Record<string, any>>('/api/stats');
}

export function getProfile() {
  return req<Profile>('/api/profile');
}

// ---------- writes ----------
export function importNative(contacts: any[]) {
  return req<{ ok: boolean; added: number; refreshed: number }>(
    '/api/import/native',
    { body: { contacts } }
  );
}

export function importStaged(opts: {
  id: number;
  fields: string[];
  follow_up_note?: string;
  follow_up_date?: string;
  priority?: number | string;
}) {
  return req<{ ok: boolean; id: number }>('/api/staged/import', { body: opts });
}

export function dismissStaged(id: number) {
  return req('/api/staged/dismiss', { body: { id } });
}

export function clearStaged(status = 'dismissed') {
  return req('/api/staged/clear', { body: { status } });
}

export function touchContact(id: number) {
  return req(`/api/contacts/${id}/touch`, { body: {} });
}

export function setReachout(id: number, on: boolean, reason?: string) {
  return req(`/api/contacts/${id}/reachout`, { body: { on, reason } });
}

export function deleteContact(id: number) {
  return req(`/api/contacts/${id}/delete`, { body: {} });
}

export function saveProfile(p: Partial<Profile>) {
  return req<Profile>('/api/profile', { body: p });
}

export function saveContact(c: Partial<Contact> & { id?: number }) {
  const path = c.id ? `/api/contacts/${c.id}` : '/api/contacts';
  return req<{ ok: boolean; id: number }>(path, { body: c });
}
