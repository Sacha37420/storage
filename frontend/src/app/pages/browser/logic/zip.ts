/**
 * Écriture d'une archive zip, sans compression (méthode 0, « stockage »).
 *
 * Pourquoi sans compression ni dépendance : les fichiers d'un espace sont
 * surtout des photos, PDF et vidéos, déjà compressés ; et le bundle initial
 * est au-dessus de son budget. Ce module suffit à produire une archive que
 * tout outil rouvre (Windows, macOS, unzip, 7-Zip).
 *
 * Limites voulues : pas de ZIP64, donc moins de 65 535 fichiers et moins de
 * 4 Gio au total — le plafond de l'interface (ARCHIVE_MAX_BYTES) est en deçà.
 * Noms en UTF-8 (bit 11 des drapeaux). Aucun import Angular : testé sous vitest.
 */

export interface ZipInput {
  /** Chemin dans l'archive, séparateur '/', sans '/' initial. */
  path: string;
  data: Uint8Array;
  /** Date de modification enregistrée (heure locale, précision 2 s). */
  date: Date;
}

const LOCAL_SIG = 0x04034b50;
const CENTRAL_SIG = 0x02014b50;
const END_SIG = 0x06054b50;
const UTF8_FLAG = 0x0800;
const VERSION = 20; // 2.0 : suffisant pour la méthode « stockage »
export const ZIP_MAX_ENTRIES = 0xffff;
export const ZIP_MAX_BYTES = 0xffffffff;

let crcTable: Uint32Array | null = null;

function table(): Uint32Array {
  if (crcTable) return crcTable;
  crcTable = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    crcTable[n] = c >>> 0;
  }
  return crcTable;
}

/** CRC-32 (IEEE 802.3), celui qu'exige le format zip. */
export function crc32(data: Uint8Array, crc = 0): number {
  const t = table();
  let c = (crc ^ 0xffffffff) >>> 0;
  for (let i = 0; i < data.length; i++) c = t[(c ^ data[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

/** Date et heure au format MS-DOS ; avant 1980, ramenée au 1ᵉʳ janvier 1980. */
export function dosDateTime(d: Date): { date: number; time: number } {
  const year = d.getFullYear();
  if (year < 1980) return { date: (1 << 5) | 1, time: 0 };
  return {
    date: ((Math.min(year, 2107) - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate(),
    time: (d.getHours() << 11) | (d.getMinutes() << 5) | Math.floor(d.getSeconds() / 2),
  };
}

/**
 * Les morceaux de l'archive, dans l'ordre : à passer tels quels à
 * `new Blob(parts)`, sans recopier les contenus en un seul tableau.
 */
export function buildZip(inputs: readonly ZipInput[]): Uint8Array[] {
  if (inputs.length > ZIP_MAX_ENTRIES) throw new Error(`Trop de fichiers pour une archive (${ZIP_MAX_ENTRIES} au plus).`);
  const encoder = new TextEncoder();
  const parts: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;

  for (const input of inputs) {
    const name = encoder.encode(input.path);
    const crc = crc32(input.data);
    const size = input.data.length;
    const { date, time } = dosDateTime(input.date);
    if (offset + 30 + name.length + size > ZIP_MAX_BYTES) throw new Error('Archive trop volumineuse (4 Gio au plus).');

    const local = new Uint8Array(30 + name.length);
    const lv = new DataView(local.buffer);
    lv.setUint32(0, LOCAL_SIG, true);
    lv.setUint16(4, VERSION, true);
    lv.setUint16(6, UTF8_FLAG, true);
    lv.setUint16(8, 0, true); // méthode : stockage
    lv.setUint16(10, time, true);
    lv.setUint16(12, date, true);
    lv.setUint32(14, crc, true);
    lv.setUint32(18, size, true); // taille compressée
    lv.setUint32(22, size, true); // taille réelle
    lv.setUint16(26, name.length, true);
    lv.setUint16(28, 0, true); // champ extra
    local.set(name, 30);
    parts.push(local, input.data);

    const entry = new Uint8Array(46 + name.length);
    const cv = new DataView(entry.buffer);
    cv.setUint32(0, CENTRAL_SIG, true);
    cv.setUint16(4, VERSION, true); // créé par
    cv.setUint16(6, VERSION, true); // nécessaire pour extraire
    cv.setUint16(8, UTF8_FLAG, true);
    cv.setUint16(10, 0, true);
    cv.setUint16(12, time, true);
    cv.setUint16(14, date, true);
    cv.setUint32(16, crc, true);
    cv.setUint32(20, size, true);
    cv.setUint32(24, size, true);
    cv.setUint16(28, name.length, true);
    // 30 extra, 32 commentaire, 34 disque, 36 attributs internes, 38 externes : 0
    cv.setUint32(42, offset, true);
    entry.set(name, 46);
    central.push(entry);

    offset += local.length + size;
  }

  const centralSize = central.reduce((s, c) => s + c.length, 0);
  const end = new Uint8Array(22);
  const ev = new DataView(end.buffer);
  ev.setUint32(0, END_SIG, true);
  ev.setUint16(8, inputs.length, true);
  ev.setUint16(10, inputs.length, true);
  ev.setUint32(12, centralSize, true);
  ev.setUint32(16, offset, true);
  return [...parts, ...central, end];
}
