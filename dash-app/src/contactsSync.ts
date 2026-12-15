// Reads the on-device iOS address book with expo-contacts and flattens
// each record into the shape importNative() expects (now a LOCAL store).
//
// NOTE: we import the *legacy* subpath. The default `expo-contacts`
// `getContactsAsync` is deprecated and throws at runtime in this SDK; the
// legacy module still provides the working Fields / requestPermissionsAsync /
// getContactsAsync API. Nothing read here leaves the device.
import * as Contacts from 'expo-contacts/legacy';
import { importNative } from './api';

// Pull a usable Instagram handle out of an expo-contacts record.
function igFromContact(c: Contacts.Contact): string | undefined {
  const socials: any[] = (c as any).socialProfiles || [];
  for (const s of socials) {
    const svc = (s.service || '').toLowerCase();
    if (svc.includes('instagram')) {
      return s.username || s.url || undefined;
    }
  }
  const urls: any[] = (c as any).urlAddresses || [];
  for (const u of urls) {
    if ((u.url || '').toLowerCase().includes('instagram.com')) return u.url;
  }
  return undefined;
}

function flatten(contact: Contacts.Contact) {
  const c = contact as any;
  const name =
    c.name ||
    [c.firstName, c.lastName].filter(Boolean).join(' ').trim() ||
    c.nickname ||
    '';
  const phone = c.phoneNumbers?.[0]?.number || '';
  const email = c.emails?.[0]?.email || '';
  return {
    name,
    phone,
    email,
    company: (c as any).company || '',
    title: (c as any).jobTitle || '',
    instagram: igFromContact(c) || '',
  };
}

export type SyncResult = {
  ok: boolean;
  added: number;
  refreshed: number;
  scanned: number;
};

export async function syncDeviceContacts(): Promise<SyncResult> {
  const { status } = await Contacts.requestPermissionsAsync();
  if (status !== 'granted') {
    throw new Error(
      'Contacts permission denied. Enable it in Settings › Dash › Contacts.'
    );
  }
  const { data } = await Contacts.getContactsAsync({
    fields: [
      Contacts.Fields.Name,
      Contacts.Fields.FirstName,
      Contacts.Fields.LastName,
      Contacts.Fields.PhoneNumbers,
      Contacts.Fields.Emails,
      Contacts.Fields.Company,
      Contacts.Fields.JobTitle,
      Contacts.Fields.SocialProfiles,
      Contacts.Fields.UrlAddresses,
    ],
  });
  const recs = data.map((c) => flatten(c as any)).filter((r) => r.name);
  if (!recs.length) {
    return { ok: true, added: 0, refreshed: 0, scanned: data.length };
  }
  const res = await importNative(recs);
  return {
    ok: !!res.ok,
    added: res.added || 0,
    refreshed: res.refreshed || 0,
    scanned: recs.length,
  };
}
