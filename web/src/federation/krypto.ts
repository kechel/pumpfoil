// Federation Stufe 3: Krypto im Browser. Gegenstueck zu server/app/federation/sicherung.py.
// Paar: RSA-OAEP 3072 / SHA-256. Privater Schluessel als PKCS8, verpackt mit AES-256-GCM aus PBKDF2-SHA256(600 000).
// Block: "PFB1" + uint32 BE Kopflaenge + Kopf-JSON {v, schluessel (RSA-verpackter AES-Key), iv} + AES-GCM(ct||tag).

const ITER = 600_000;
const b64 = (b: ArrayBuffer | Uint8Array) => btoa(String.fromCharCode(...new Uint8Array(b as ArrayBuffer)));
const unb64 = (s: string) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0)) as unknown as BufferSource & Uint8Array;
const bs = (u: Uint8Array) => u as unknown as BufferSource;

export type Verpackt = { salt: string; iv: string; iter: number; daten: string };

async function passKey(pass: string, salt: Uint8Array, iter: number) {
  const basis = await crypto.subtle.importKey("raw", bs(new TextEncoder().encode(pass)), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({ name: "PBKDF2", salt: bs(salt), iterations: iter, hash: "SHA-256" }, basis,
    { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

export async function paarErzeugen(pass: string): Promise<{ oeffentlich: string; privat_verpackt: Verpackt }> {
  const paar = await crypto.subtle.generateKey({ name: "RSA-OAEP", modulusLength: 3072,
    publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["encrypt", "decrypt"]);
  const spki = await crypto.subtle.exportKey("spki", paar.publicKey);
  const pkcs8 = await crypto.subtle.exportKey("pkcs8", paar.privateKey);
  const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
  const daten = await crypto.subtle.encrypt({ name: "AES-GCM", iv: bs(iv) }, await passKey(pass, salt, ITER), pkcs8);
  return { oeffentlich: b64(spki), privat_verpackt: { salt: b64(salt), iv: b64(iv), iter: ITER, daten: b64(daten) } };
}

export async function privatAuspacken(v: Verpackt, pass: string): Promise<CryptoKey> {
  let pkcs8: ArrayBuffer;
  try {
    pkcs8 = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(v.iv) }, await passKey(pass, unb64(v.salt), v.iter), unb64(v.daten));
  } catch {
    throw new Error("Passphrase falsch");
  }
  return crypto.subtle.importKey("pkcs8", pkcs8, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["decrypt"]);
}

export async function blockEntschluesseln(privat: CryptoKey, blob: ArrayBuffer): Promise<any> {
  const b = new Uint8Array(blob);
  if (String.fromCharCode(...b.slice(0, 4)) !== "PFB1") throw new Error("kein Block");
  const n = new DataView(blob).getUint32(4);
  const kopf = JSON.parse(new TextDecoder().decode(b.slice(8, 8 + n)));
  const roh = await crypto.subtle.decrypt({ name: "RSA-OAEP" }, privat, unb64(kopf.schluessel));
  const key = await crypto.subtle.importKey("raw", roh, "AES-GCM", false, ["decrypt"]);
  const klar = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(kopf.iv) }, key, bs(b.slice(8 + n)));
  return JSON.parse(new TextDecoder().decode(klar));
}

// Notfall-Kennung (AUFTRAG-1 S5): 26 Zeichen Base32 (130 Bit), in Vierergruppen angezeigt. Der Server bekommt nur
// den SHA-256 — gleiche Normierung wie server/app/federation/notfall.py kennung_hash.
const B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
export function kennungErzeugen(): string {
  const z = crypto.getRandomValues(new Uint8Array(26));
  const roh = Array.from(z, (b) => B32[b & 31]).join("");
  return roh.match(/.{1,4}/g)!.join("-");
}
export async function kennungHash(kennung: string): Promise<string> {
  const rein = Array.from(kennung.toUpperCase()).filter((c) => B32.includes(c)).join("");
  const h = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(rein));
  return Array.from(new Uint8Array(h), (b) => b.toString(16).padStart(2, "0")).join("");
}

// Notfall-Anmeldung: die mit dem oeffentlichen Schluessel verschluesselte Zufallszahl zurueckgeben.
export async function raetselLoesen(privat: CryptoKey, raetselB64: string): Promise<string> {
  const zahl = await crypto.subtle.decrypt({ name: "RSA-OAEP" }, privat, unb64(raetselB64));
  return b64(zahl);
}
