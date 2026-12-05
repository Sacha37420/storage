import { describe, expect, it } from 'vitest';

import { ARCHIVE_MAX_BYTES, dedupePaths, planArchive } from './archive';
import { FileMeta, buildEntries } from './entries';

const meta = (relative_path: string, size = 10): FileMeta => ({
  namespace: 'alice', relative_path, size, content_type: '', uploaded_by_email: 'alice@example.org',
  created_at: '2026-12-01T10:00:00Z', updated_at: '2026-12-01T10:00:00Z',
});

const NFD_E = 'é'; // « é » décomposé (macOS)
const NFC_E = 'é'; // « é » composé

describe('dedupePaths', () => {
  it('laisse intacts des chemins distincts', () => {
    expect(dedupePaths(['a.txt', 'b.txt', 'd/a.txt'])).toEqual(['a.txt', 'b.txt', 'd/a.txt']);
  });

  it('renomme un fichier qui ne diffère que par la casse', () => {
    expect(dedupePaths(['Photo.jpg', 'photo.jpg', 'PHOTO.JPG'])).toEqual(['Photo.jpg', 'photo (2).jpg', 'PHOTO (3).JPG']);
  });

  it('normalise les accents en NFC et renomme les formes équivalentes', () => {
    const out = dedupePaths([`${NFD_E}t${NFD_E}.txt`, `${NFC_E}t${NFC_E}.txt`]);
    expect(out[0]).toBe(`${NFC_E}t${NFC_E}.txt`);
    expect(out[1]).toBe(`${NFC_E}t${NFC_E} (2).txt`);
    expect(out.every(p => p === p.normalize('NFC'))).toBe(true);
  });

  it('fusionne deux dossiers équivalents et dédoublonne leur contenu', () => {
    expect(dedupePaths(['Été/a.txt', `${NFD_E}t${NFD_E}/b.txt`.replace(NFD_E, 'É'), 'été/a.txt']))
      .toEqual(['Été/a.txt', 'Été/b.txt', 'Été/a (2).txt']);
  });

  it('un fichier et un dossier du même nom ne se marchent pas dessus', () => {
    expect(dedupePaths(['notes/x.txt', 'Notes'])).toEqual(['notes/x.txt', 'Notes (2)']);
    expect(dedupePaths(['notes', 'Notes/x.txt'])).toEqual(['notes', 'Notes (2)/x.txt']);
  });

  it('sans extension, et nom qui porte déjà un suffixe', () => {
    expect(dedupePaths(['LISEZMOI', 'lisezmoi', 'a (2).txt', 'A (2).txt']))
      .toEqual(['LISEZMOI', 'lisezmoi (2)', 'a (2).txt', 'A (2) (2).txt']);
  });
});

describe('planArchive', () => {
  const files = [
    meta('docs/a.txt', 3), meta('docs/b.pdf', 5), meta('docs/c.png', 7),
    meta('docs/sous/d.txt', 11), meta('docs/sous/e/f.txt', 13), meta('ailleurs.txt', 17),
  ];

  it('3 fichiers et un sous-dossier, chemins relatifs au dossier courant', () => {
    const entries = buildEntries(files, 'docs');
    const plan = planArchive(files, entries, 'docs', 'alice');
    expect(plan.items.map(i => i.path).sort()).toEqual(['a.txt', 'b.pdf', 'c.png', 'sous/d.txt', 'sous/e/f.txt']);
    expect(plan.totalBytes).toBe(3 + 5 + 7 + 11 + 13);
    expect(plan.name).toBe('docs.zip');
    expect(plan.refusal).toBeNull();
  });

  it('un dossier seul donne son nom à l\'archive et garde son nom dans les chemins', () => {
    const sous = buildEntries(files, 'docs').find(e => e.name === 'sous')!;
    const plan = planArchive(files, [sous], 'docs', 'alice');
    expect(plan.name).toBe('sous.zip');
    expect(plan.items.map(i => i.path)).toEqual(['sous/d.txt', 'sous/e/f.txt']);
  });

  it('à la racine, l\'archive prend le nom de l\'espace', () => {
    const plan = planArchive(files, buildEntries(files, ''), '', 'alice');
    expect(plan.name).toBe('alice.zip');
    expect(plan.items).toHaveLength(6);
  });

  it('refuse au-delà du plafond, avant tout téléchargement', () => {
    const entries = buildEntries(files, 'docs');
    expect(planArchive(files, entries, 'docs', 'alice', 39).refusal).toBeNull();
    expect(planArchive(files, entries, 'docs', 'alice', 38).refusal).toBe('Sélection trop volumineuse pour une archive : 39 o, plafond 38 o.');
    expect(ARCHIVE_MAX_BYTES).toBe(2 * 1024 ** 3);
  });

  it('refuse une sélection sans fichier (dossier encore vide)', () => {
    const pending = buildEntries([], '', ['vide']);
    expect(planArchive([], pending, '', 'alice').refusal).toMatch(/aucun fichier/);
  });
});
