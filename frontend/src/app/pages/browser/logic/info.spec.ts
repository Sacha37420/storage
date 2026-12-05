import { describe, expect, it } from 'vitest';

import { FileMeta, buildEntries } from './entries';
import { SELECT_PARAM, entryLink, formatDate, infoRows } from './info';

const utc = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'UTC' });

const files: FileMeta[] = [
  { namespace: 'alice', relative_path: 'docs/été/facture n°1.pdf', size: 2048, content_type: 'application/pdf',
    uploaded_by_email: 'bob@example.org', created_at: '2026-12-01T09:00:00Z', updated_at: '2026-12-02T10:30:00Z' },
  { namespace: 'alice', relative_path: 'docs/été/b.bin', size: 1, content_type: '',
    uploaded_by_email: '', created_at: '2026-12-01T09:00:00Z', updated_at: '2026-12-03T08:00:00Z' },
];
const folder = buildEntries(files, 'docs')[0];
const [pdf, bin] = buildEntries(files, 'docs/été').sort((a, b) => a.name.localeCompare(b.name)).reverse();

describe('infoRows', () => {
  it('fichier : chemin, type, taille, créé, modifié, déposé par', () => {
    expect(infoRows(pdf, 'alice', utc)).toEqual([
      { label: 'Chemin', value: 'alice/docs/été/facture n°1.pdf' },
      { label: 'Type', value: 'application/pdf' },
      { label: 'Taille', value: `2.0 Ko (2${' '}048 octets)` },
      { label: 'Créé', value: '01/12/2026 09:00' },
      { label: 'Modifié', value: '02/12/2026 10:30' },
      { label: 'Déposé par', value: 'bob@example.org' },
    ]);
  });

  it('fichier sans type ni déposant connus', () => {
    const rows = infoRows(bin, 'alice', utc);
    expect(rows.find(r => r.label === 'Type')?.value).toBe('inconnu');
    expect(rows.find(r => r.label === 'Déposé par')?.value).toBe('—');
  });

  it('dossier : chemin, contenu, taille, dernière modification', () => {
    expect(infoRows(folder, 'alice', utc)).toEqual([
      { label: 'Chemin', value: 'alice/docs/été' },
      { label: 'Contenu', value: '2 fichiers' },
      { label: 'Taille', value: '2.0 Ko' },
      { label: 'Dernière modification', value: '03/12/2026 08:00' },
    ]);
  });

  it('dossier vide, date absente ou illisible', () => {
    const vide = buildEntries([], '', ['vide'])[0];
    expect(infoRows(vide, 'alice', utc).find(r => r.label === 'Contenu')?.value).toBe('vide');
    expect(formatDate(null)).toBe('—');
    expect(formatDate('pas une date')).toBe('—');
  });
});

describe('entryLink', () => {
  it('dossier : ouvre le dossier, segments encodés, préfixe de l\'app conservé', () => {
    expect(entryLink('https://lab.example/storage/', 'alice', folder)).toBe('https://lab.example/storage/alice/docs/%C3%A9t%C3%A9');
  });

  it('fichier : ouvre son dossier avec le fichier sélectionné', () => {
    const url = new URL(entryLink('https://lab.example/storage/', 'alice', pdf));
    expect(url.pathname).toBe('/storage/alice/docs/%C3%A9t%C3%A9');
    expect(url.searchParams.get(SELECT_PARAM)).toBe('facture n°1.pdf');
  });

  it('base sans « / » final, et fichier à la racine', () => {
    const racine = buildEntries([{ ...files[0], relative_path: 'a b.txt' }], '')[0];
    expect(entryLink('https://lab.example/storage', 'alice', racine)).toBe('https://lab.example/storage/alice?sel=a+b.txt');
  });
});
