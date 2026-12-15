// LOCAL, on-device data layer for the Contacts feature.
//
// This used to be a typed client for the rolodex / Contacts backend. It is now
// a 100% local store: contacts, staged ("review") contacts, and the profile all
// live in a single JSON file in the app's document directory. NOTHING here ever
// touches the network — there is no server, no token, no account.
//
// The public surface (function names + return shapes) is unchanged so that the
// screens keep working without edits.
import { File, Paths } from 'expo-file-system';

// Kept as a harmless constant for anything that still imports it. It is never
// used to make a request.
export const API_BASE = 'local';

// ---------- persistence ----------
const STORE_FILE = 'rolodex-local.json';

type Store = {
  contacts: Contact[];
  staged: Staged[];
  profile: Profile;
  seq: number; // monotonically increasing id generator
};

function emptyStore(): Store {
  return {
    contacts: [],
    staged: [],
    profile: { owner: 'local' },
    seq: 1,
  };
}

let CACHE: Store | null = null;

function storeFile(): File {
  return new File(Paths.document, STORE_FILE);
}

async function loadStore(): Promise<Store> {
  if (CACHE) return CACHE;
  try {
    const f = storeFile();
    if (f.exists) {
      const raw = await f.text();
      const parsed = raw ? (JSON.parse(raw) as Partial<Store>) : {};
      CACHE = {
        contacts: Array.isArray(parsed.contacts) ? parsed.contacts : [],
        staged: Array.isArray(parsed.staged) ? parsed.staged : [],
        profile:
          parsed.profile && typeof parsed.profile === 'object'
            ? (parsed.profile as Profile)
            : { owner: 'local' },
        seq: typeof parsed.seq === 'number' && parsed.seq > 0 ? parsed.seq : 1,
      };
    } else {
      CACHE = emptyStore();
    }
  } catch {
    CACHE = emptyStore();
  }
  return CACHE;
}

async function saveStore(s: Store): Promise<void> {
  CACHE = s;
  try {
    const f = storeFile();
    if (!f.exists) f.create();
    await f.write(JSON.stringify(s));
  } catch {
    /* non-fatal — the in-memory cache still reflects the write */
  }
}

function nextId(s: Store): number {
  const id = s.seq;
  s.seq = s.seq + 1;
  return id;
}

function daysSince(iso?: string | null): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  const diff = Date.now() - t;
  return Math.max(0, Math.floor(diff / 86400000));
}

function withDerived(c: Contact): Contact {
  return { ...c, days_since_contact: daysSince(c.last_contacted) };
}

function matchQuery(hay: (string | undefined)[], q: string): boolean {
  if (!q) return true;
  const needle = q.trim().toLowerCase();
  if (!needle) return true;
  return hay.some((h) => (h || '').toLowerCase().includes(needle));
}

// ---------- auth (local no-ops) ----------
// There is no account in local mode. Auth always "succeeds" so the login gate
// is effectively disabled and the app is always authed.
export class AuthError extends Error {}

export async function loadToken(): Promise<string | null> {
  // Warm the store so the first screen render is fast.
  await loadStore();
  return null;
}

export async function getEmail(): Promise<string | null> {
  return null;
}

export async function login(_email: string, _password: string) {
  await loadStore();
  return { ok: true as const, token: 'local' };
}

export async function signup(_email: string, _password: string) {
  await loadStore();
  return { ok: true as const, token: 'local' };
}

export async function logout() {
  // Nothing to sign out of in local mode.
  return;
}

export function isAuthed() {
  // Always authed — local mode, no account.
  return true;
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
export async function listContacts(q = '', category = '', filter = ''): Promise<Contact[]> {
  const s = await loadStore();
  let list = s.contacts.slice();

  if (category) list = list.filter((c) => (c.category || '') === category);

  if (filter === 'reachout' || filter === 'follow_up') {
    list = list.filter((c) => !!c.reach_out);
  }

  if (q) {
    list = list.filter((c) =>
      matchQuery(
        [c.name, c.company, c.title, c.email, c.instagram, c.location, c.notes, c.tags],
        q
      )
    );
  }

  list.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
  return list.map(withDerived);
}

export async function getContact(id: number): Promise<Contact> {
  const s = await loadStore();
  const c = s.contacts.find((x) => x.id === id);
  if (!c) throw new Error('Contact not found.');
  return withDerived(c);
}

export async function listStaged(
  status = 'new',
  q = ''
): Promise<{ staged: Staged[]; counts: Record<string, number> }> {
  const s = await loadStore();
  const counts: Record<string, number> = {};
  for (const st of s.staged) {
    const k = st.status || 'new';
    counts[k] = (counts[k] || 0) + 1;
  }
  let list = s.staged.filter((st) => (st.status || 'new') === status);
  if (q) {
    list = list.filter((st) =>
      matchQuery([st.name, st.company, st.title, st.email, st.instagram, st.location], q)
    );
  }
  list.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
  return { staged: list, counts };
}

export async function getStats(): Promise<Record<string, any>> {
  const s = await loadStore();
  const total = s.contacts.length;
  const reach_out = s.contacts.filter((c) => !!c.reach_out).length;
  const staged_new = s.staged.filter((st) => (st.status || 'new') === 'new').length;
  const categories: Record<string, number> = {};
  for (const c of s.contacts) {
    const k = c.category || 'uncategorized';
    categories[k] = (categories[k] || 0) + 1;
  }
  return { total, contacts: total, reach_out, staged_new, categories };
}

export async function getProfile(): Promise<Profile> {
  const s = await loadStore();
  return { ...s.profile };
}

// ---------- writes ----------
function normPhone(p?: string): string {
  return (p || '').replace(/[^0-9+]/g, '');
}

function stagedKey(name?: string, phone?: string): string {
  return `${(name || '').trim().toLowerCase()}|${normPhone(phone)}`;
}

export async function importNative(
  contacts: any[]
): Promise<{ ok: boolean; added: number; refreshed: number; scanned: number }> {
  const s = await loadStore();
  const scanned = contacts.length;
  let added = 0;
  let refreshed = 0;

  // Index existing staged + already-imported contacts so we can dedupe.
  const stagedByKey = new Map<string, Staged>();
  for (const st of s.staged) stagedByKey.set(stagedKey(st.name, st.phone), st);
  const contactKeys = new Set(s.contacts.map((c) => stagedKey(c.name, c.phone)));

  for (const raw of contacts) {
    const name = String(raw?.name || '').trim();
    if (!name) continue;
    const phone = String(raw?.phone || '');
    const key = stagedKey(name, phone);

    const fields = {
      name,
      phone: phone || undefined,
      email: raw?.email || undefined,
      company: raw?.company || undefined,
      title: raw?.title || undefined,
      instagram: raw?.instagram || undefined,
      location: raw?.location || undefined,
      source: 'icloud',
    };

    // Already a saved contact — refresh any newly-available details on it.
    if (contactKeys.has(key)) {
      const existing = s.contacts.find((c) => stagedKey(c.name, c.phone) === key);
      if (existing) {
        let changed = false;
        for (const f of ['phone', 'email', 'company', 'title', 'instagram', 'location'] as const) {
          const v = (fields as any)[f];
          if (v && !(existing as any)[f]) {
            (existing as any)[f] = v;
            changed = true;
          }
        }
        if (changed) refreshed += 1;
      }
      continue;
    }

    const existingStaged = stagedByKey.get(key);
    if (existingStaged) {
      // Refresh details on the existing staged record; reset to 'new' so it
      // resurfaces in Review.
      let changed = false;
      for (const f of ['phone', 'email', 'company', 'title', 'instagram', 'location'] as const) {
        const v = (fields as any)[f];
        if (v && !(existingStaged as any)[f]) {
          (existingStaged as any)[f] = v;
          changed = true;
        }
      }
      if ((existingStaged.status || 'new') !== 'new') {
        existingStaged.status = 'new';
        changed = true;
      }
      if (changed) refreshed += 1;
    } else {
      const st: Staged = { id: nextId(s), status: 'new', ...fields };
      s.staged.push(st);
      stagedByKey.set(key, st);
      added += 1;
    }
  }

  await saveStore(s);
  return { ok: true, added, refreshed, scanned };
}

export async function importStaged(opts: {
  id: number;
  fields: string[];
  follow_up_note?: string;
  follow_up_date?: string;
  priority?: number | string;
}): Promise<{ ok: boolean; id: number }> {
  const s = await loadStore();
  const st = s.staged.find((x) => x.id === opts.id);
  if (!st) throw new Error('That person is no longer in Review.');

  const allow = new Set(opts.fields && opts.fields.length ? opts.fields : ['name']);
  allow.add('name'); // name is always required

  const pick = (k: keyof Staged): string | undefined =>
    allow.has(k as string) ? ((st as any)[k] as string | undefined) : undefined;

  const prioMap: Record<string, number> = { high: 3, normal: 2, low: 1 };
  const priority =
    typeof opts.priority === 'number'
      ? opts.priority
      : prioMap[String(opts.priority || 'normal')] ?? 2;

  const contact: Contact = {
    id: nextId(s),
    name: st.name,
    company: pick('company'),
    title: pick('title'),
    category: pick('category'),
    phone: pick('phone'),
    email: pick('email'),
    location: pick('location'),
    instagram: pick('instagram'),
    notes:
      [pick('notes'), opts.follow_up_note?.trim() ? `Follow-up: ${opts.follow_up_note.trim()}` : '']
        .filter(Boolean)
        .join('\n') || undefined,
    how_met: st.source === 'instagram' ? 'Instagram' : 'iCloud',
    priority,
    last_contacted: null,
    met_date: new Date().toISOString(),
    reach_out: opts.follow_up_note?.trim() || opts.follow_up_date?.trim() ? 1 : 0,
    reach_reason:
      [
        opts.follow_up_note?.trim() || undefined,
        opts.follow_up_date?.trim() ? `by ${opts.follow_up_date.trim()}` : undefined,
      ]
        .filter(Boolean)
        .join(' ') || undefined,
  };

  s.contacts.push(contact);
  // Remove it from Review now that it's a real contact.
  s.staged = s.staged.filter((x) => x.id !== opts.id);
  await saveStore(s);
  return { ok: true, id: contact.id };
}

export async function dismissStaged(id: number): Promise<{ ok: boolean }> {
  const s = await loadStore();
  const st = s.staged.find((x) => x.id === id);
  if (st) st.status = 'dismissed';
  await saveStore(s);
  return { ok: true };
}

export async function clearStaged(status = 'dismissed'): Promise<{ ok: boolean }> {
  const s = await loadStore();
  s.staged = s.staged.filter((st) => (st.status || 'new') !== status);
  await saveStore(s);
  return { ok: true };
}

export async function touchContact(id: number): Promise<{ ok: boolean }> {
  const s = await loadStore();
  const c = s.contacts.find((x) => x.id === id);
  if (c) c.last_contacted = new Date().toISOString();
  await saveStore(s);
  return { ok: true };
}

export async function setReachout(
  id: number,
  on: boolean,
  reason?: string
): Promise<{ ok: boolean }> {
  const s = await loadStore();
  const c = s.contacts.find((x) => x.id === id);
  if (c) {
    c.reach_out = on ? 1 : 0;
    if (reason !== undefined) c.reach_reason = reason;
    if (!on) c.reach_reason = undefined;
  }
  await saveStore(s);
  return { ok: true };
}

export async function deleteContact(id: number): Promise<{ ok: boolean }> {
  const s = await loadStore();
  s.contacts = s.contacts.filter((x) => x.id !== id);
  await saveStore(s);
  return { ok: true };
}

export async function saveProfile(p: Partial<Profile>): Promise<Profile> {
  const s = await loadStore();
  s.profile = { ...s.profile, ...p, owner: 'local' };
  await saveStore(s);
  return { ...s.profile };
}

export async function saveContact(
  c: Partial<Contact> & { id?: number }
): Promise<{ ok: boolean; id: number }> {
  const s = await loadStore();
  if (c.id) {
    const existing = s.contacts.find((x) => x.id === c.id);
    if (!existing) throw new Error('Contact not found.');
    Object.assign(existing, c);
    await saveStore(s);
    return { ok: true, id: existing.id };
  }
  const id = nextId(s);
  const created: Contact = {
    id,
    name: c.name || 'Unnamed',
    ...c,
    last_contacted: c.last_contacted ?? null,
  };
  s.contacts.push(created);
  await saveStore(s);
  return { ok: true, id };
}
