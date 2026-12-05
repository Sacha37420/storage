/**
 * Ce que contiendra une archive : quels fichiers, sous quels chemins, et si
 * elle reste sous le plafond. Logique pure, testée sous vitest
 * (archive.spec.ts) ; l'écriture du zip est dans zip.ts.
 */
import { Entry, FileMeta, filesOfEntries, formatSize, prefixOf, splitName } from './entries';

/** Plafond annoncé : l'archive est fabriquée dans la mémoire du navigateur. */
export const ARCHIVE_MAX_BYTES = 2 * 1024 * 1024 * 1024;

export interface ArchiveItem {
  file: FileMeta;
  /** Chemin dans l'archive, relatif au dossier courant, normalisé NFC. */
  path: string;
}

export interface ArchivePlan {
  items: ArchiveItem[];
  totalBytes: number;
  /** Nom proposé pour le fichier .zip. */
  name: string;
  /** Message à afficher si l'archive ne peut pas être fabriquée ; null sinon. */
  refusal: string | null;
}

/** Clé de comparaison : deux noms qui s'extrairaient au même endroit (casse, forme Unicode). */
const collisionKey = (path: string) => path.normalize('NFC').toLocaleLowerCase('fr');

function withSuffix(name: string, n: number, isFile: boolean): string {
  const [stem, ext] = isFile ? splitName(name) : [name, ''];
  return `${stem} (${n})${ext}`;
}

/**
 * Rend chaque chemin unique au sens de `collisionKey`, segment par segment :
 * « Photo.jpg » à côté de « photo.jpg » devient « photo (2).jpg », et un
 * dossier renommé emporte tout son contenu sous le nouveau nom. Les chemins
 * reçus sont supposés distincts entre eux (ils le sont dans un espace).
 */
export function dedupePaths(paths: readonly string[]): string[] {
  /** Par dossier de l'archive (chemin retenu) : clés prises, et dossiers déjà nommés. */
  const used = new Map<string, Set<string>>();
  const folders = new Map<string, Map<string, string>>();
  return paths.map(raw => {
    const segments = raw.normalize('NFC').split('/');
    let parent = '';
    const result: string[] = [];
    segments.forEach((segment, i) => {
      const isFile = i === segments.length - 1;
      const taken = used.get(parent) ?? new Set<string>();
      used.set(parent, taken);
      const known = folders.get(parent) ?? new Map<string, string>();
      folders.set(parent, known);
      let name = isFile ? undefined : known.get(collisionKey(segment));
      if (name === undefined) {
        name = segment;
        for (let n = 2; taken.has(collisionKey(name)); n++) name = withSuffix(segment, n, isFile);
        taken.add(collisionKey(name));
        if (!isFile) known.set(collisionKey(segment), name);
      }
      result.push(name);
      parent = parent ? `${parent}/${name}` : name;
    });
    return result.join('/');
  });
}

/**
 * Plan d'archive pour une sélection affichée dans `folder` (dossier courant
 * de l'espace `namespace`). Un dossier sélectionné apporte tout son contenu.
 */
export function planArchive(
  files: readonly FileMeta[], selection: readonly Entry[], folder: string, namespace: string,
  maxBytes = ARCHIVE_MAX_BYTES,
): ArchivePlan {
  const picked = filesOfEntries(files, selection);
  const prefix = prefixOf(folder);
  const relative = picked.map(f => (f.relative_path.startsWith(prefix) ? f.relative_path.slice(prefix.length) : f.relative_path));
  const paths = dedupePaths(relative);
  const items = picked.map((file, i) => ({ file, path: paths[i] }));
  const totalBytes = picked.reduce((s, f) => s + f.size, 0);

  const base = selection.length === 1 && selection[0].kind === 'folder'
    ? selection[0].name
    : (folder ? folder.split('/').pop()! : namespace) || 'archive';

  let refusal: string | null = null;
  if (items.length === 0) refusal = 'Rien à archiver : la sélection ne contient aucun fichier.';
  else if (totalBytes > maxBytes) {
    refusal = `Sélection trop volumineuse pour une archive : ${formatSize(totalBytes)}, plafond ${formatSize(maxBytes)}.`;
  }

  return { items, totalBytes, name: `${base.normalize('NFC')}.zip`, refusal };
}
