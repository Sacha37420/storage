import { describe, expect, it } from 'vitest';
import { crc32 as nodeCrc32 } from 'node:zlib';

import { buildZip, crc32, dosDateTime } from './zip';

/** Lecteur indépendant de zip.ts : part de la fin (répertoire central), comme les vrais outils. */
function readZip(bytes: Uint8Array) {
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const end = bytes.length - 22;
  expect(v.getUint32(end, true)).toBe(0x06054b50);
  const count = v.getUint16(end + 10, true);
  const centralSize = v.getUint32(end + 12, true);
  let p = v.getUint32(end + 16, true);
  expect(p + centralSize).toBe(end);
  const decoder = new TextDecoder('utf-8', { fatal: true });
  const out: { name: string; data: Uint8Array; crc: number; flags: number; method: number; date: number; time: number }[] = [];
  for (let i = 0; i < count; i++) {
    expect(v.getUint32(p, true)).toBe(0x02014b50);
    const flags = v.getUint16(p + 8, true);
    const method = v.getUint16(p + 10, true);
    const time = v.getUint16(p + 12, true);
    const date = v.getUint16(p + 14, true);
    const crc = v.getUint32(p + 16, true);
    const size = v.getUint32(p + 24, true);
    const nameLen = v.getUint16(p + 28, true);
    const extraLen = v.getUint16(p + 30, true);
    const commentLen = v.getUint16(p + 32, true);
    const localOffset = v.getUint32(p + 42, true);
    const name = decoder.decode(bytes.subarray(p + 46, p + 46 + nameLen));
    // L'en-tête local doit dire la même chose que le répertoire central.
    expect(v.getUint32(localOffset, true)).toBe(0x04034b50);
    expect(v.getUint32(localOffset + 14, true)).toBe(crc);
    expect(v.getUint32(localOffset + 22, true)).toBe(size);
    const lName = v.getUint16(localOffset + 26, true);
    const lExtra = v.getUint16(localOffset + 28, true);
    expect(decoder.decode(bytes.subarray(localOffset + 30, localOffset + 30 + lName))).toBe(name);
    const start = localOffset + 30 + lName + lExtra;
    out.push({ name, data: bytes.slice(start, start + size), crc, flags, method, date, time });
    p += 46 + nameLen + extraLen + commentLen;
  }
  return out;
}

function concat(parts: Uint8Array[]): Uint8Array {
  const total = parts.reduce((s, x) => s + x.length, 0);
  const out = new Uint8Array(total);
  let o = 0;
  for (const x of parts) { out.set(x, o); o += x.length; }
  return out;
}

const enc = (s: string) => new TextEncoder().encode(s);

describe('crc32', () => {
  it('donne les valeurs de référence', () => {
    expect(crc32(new Uint8Array())).toBe(0);
    expect(crc32(enc('123456789'))).toBe(0xcbf43926);
    expect(crc32(enc('The quick brown fox jumps over the lazy dog'))).toBe(0x414fa339);
  });

  it('égale celui de zlib sur des octets quelconques', () => {
    const data = new Uint8Array(70_000).map((_, i) => (i * 7919) & 0xff);
    expect(crc32(data)).toBe(nodeCrc32(data));
  });
});

describe('dosDateTime', () => {
  it('encode date et heure locales', () => {
    expect(dosDateTime(new Date(2026, 11, 5, 14, 30, 59))).toEqual({
      date: ((2026 - 1980) << 9) | (12 << 5) | 5,
      time: (14 << 11) | (30 << 5) | 29,
    });
  });

  it('ramène une date antérieure à 1980 au 1er janvier 1980', () => {
    expect(dosDateTime(new Date(1970, 0, 1))).toEqual({ date: (1 << 5) | 1, time: 0 });
  });
});

describe('buildZip', () => {
  const date = new Date(2026, 11, 5, 10, 0, 0);

  it('produit une archive relisible, contenu identique octet par octet', () => {
    const binaire = new Uint8Array(5000).map((_, i) => (i * 31 + 7) & 0xff);
    const inputs = [
      { path: 'a.txt', data: enc('bonjour\n'), date },
      { path: 'photos/été 2026/plage.jpg', data: binaire, date },
      { path: 'vide.bin', data: new Uint8Array(), date },
    ];
    const entries = readZip(concat(buildZip(inputs)));
    expect(entries.map(e => e.name)).toEqual(inputs.map(i => i.path));
    entries.forEach((e, i) => {
      expect(e.data).toEqual(inputs[i].data);
      expect(e.crc).toBe(nodeCrc32(inputs[i].data));
      expect(e.method).toBe(0);
      expect(e.flags & 0x0800).toBe(0x0800); // noms en UTF-8
      expect(e.date).toBe(dosDateTime(date).date);
    });
  });

  it('archive vide valide', () => {
    expect(readZip(concat(buildZip([])))).toEqual([]);
  });

  it('ne recopie pas les contenus : les morceaux renvoient aux tableaux d\'origine', () => {
    const data = enc('x'.repeat(100));
    expect(buildZip([{ path: 'x', data, date }])).toContain(data);
  });
});
