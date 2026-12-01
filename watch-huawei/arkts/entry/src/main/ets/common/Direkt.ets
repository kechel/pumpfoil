/*
 * Direkt zum Server, ohne Handy (Jan, 08.10.2026: „dann gehts ohne app und auch fuer leute mit
 * iphone"). Nur ArkTS-Uhren (Watch 5): Lite-Apps haben kein Netz.
 *
 * Koppeln wie Garmin/Amazfit (Reverse-Pairing): die Uhr holt per /api/devices/pair-init einen Code,
 * der Nutzer gibt ihn auf pumpfoil.org (Konto) ein, die Uhr fragt per /pair-poll, bis das
 * Geraete-Token da ist. Danach: Konfiguration per /api/devices/config, Sessions per Ingest — mit
 * denselben Pfaden und Koerpern wie die Android-Bruecke.
 *
 * Seit 13.10.2026 der EINZIGE Upload-Weg der Watch 5: Huawei hat die Wear-Engine-Berechtigung
 * abgelehnt und empfiehlt, dass Uhren mit Internet selbst hochladen. Ungekoppelt warten die
 * Aufnahmen auf der Uhr, bis gekoppelt ist.
 *
 * UNGEPRUEFT auf echter Uhr: ob eine Watch 5 ohne gekoppeltes Android-Handy ins Netz kommt (WLAN,
 * eSIM oder ueber die Health-App am iPhone). Im DevEco-Emulator geht das Netz ueber den Mac.
 */
import { http } from '@kit.NetworkKit';
import { BusinessError } from '@kit.BasicServicesKit';
import { SERVER } from './Konfig';

export interface Antwort {
  code: number;   // HTTP-Status, 0 = kein Netz/Zeitueberschreitung
  text: string;
}

export interface PairInit {
  code: string;
  claim_token: string;
}

export interface PairPoll {
  device_token: string | null;
}

export interface SessionAntwort {
  received_chunks?: number[];
}

export interface ChunkAntwort {
  received?: number[];
}

interface PairInitKoerper {
  label: string;
  platform: string;
  old_token?: string;   // vorher verbunden (Konto-Wechsel): der Server widerruft es beim Abholen des neuen
}

/** {"phone_rec": {"state": 0|1|2, "ago_min": n}} aus /devices/config und /devices/live-status. */
export interface PhoneRec {
  state: number;
  ago_min: number;
}
export interface PhoneRecHuelle {
  phone_rec?: PhoneRec;
}

/** Eine Anfrage; loest nie mit einem Fehler aus, sondern liefert code 0 + Meldung. */
export function anfrage(methode: string, pfad: string, body: string, token: string): Promise<Antwort> {
  const h: Record<string, string> = {};
  h['Content-Type'] = 'application/json';
  if (token !== '') {
    h['X-Device-Token'] = token;
  }
  return anfrageUrl(methode, SERVER + pfad, body, h, 15000);
}

/**
 * Anfrage an eine volle Adresse mit eigenen Kopfzeilen — auch fuer den Ersatz-Server (Ersatz.ets: dort nie mit
 * Geraete-Token). `verbindenMs` = Wartezeit fuers Verbinden (Erreichbarkeits-Pruefung kurz, ~5 s).
 */
export function anfrageUrl(methode: string, url: string, body: string, h: Record<string, string>,
  verbindenMs: number): Promise<Antwort> {
  const req: http.HttpRequest = http.createHttp();
  const opt: http.HttpRequestOptions = {
    method: methode === 'GET' ? http.RequestMethod.GET : http.RequestMethod.POST,
    header: h,
    extraData: methode === 'GET' ? undefined : body,
    connectTimeout: verbindenMs,
    readTimeout: verbindenMs < 15000 ? verbindenMs : 30000,
    expectDataType: http.HttpDataType.STRING
  };
  return req.request(url, opt).then((r: http.HttpResponse) => {
    req.destroy();
    const a: Antwort = { code: r.responseCode, text: typeof r.result === 'string' ? r.result as string : '' };
    return a;
  }).catch((e: BusinessError) => {
    req.destroy();
    const a: Antwort = { code: 0, text: 'netz ' + e.code };
    return a;
  });
}

export function pairInitKoerper(label: string, altesToken: string): string {
  const k: PairInitKoerper = { label: label.substring(0, 120), platform: 'huawei' };
  if (altesToken !== '') {
    k.old_token = altesToken;
  }
  return JSON.stringify(k);
}
