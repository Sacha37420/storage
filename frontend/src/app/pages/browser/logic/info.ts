/**
 * Panneau « Informations » et « Copier le lien » : logique pure, testée sous
 * vitest (info.spec.ts). Le lien mène à l'interface de storage, jamais au
 * contenu brut : l'ouvrir exige une connexion et un droit sur l'espace
 * (décision Q4 du propriétaire, pas de lien public).
 */
import { Entry, formatSize } from './entries';

export interface InfoRow { label: string; value: string; }

/** Paramètre d'URL qui sélectionne un fichier à l'ouverture du dossier. */
export const SELECT_PARAM = 'sel';

const dateFormat = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'long', timeStyle: 'short' });

export function formatDate(iso: string | null | undefined, format: Intl.DateTimeFormat = dateFormat): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '—' : format.format(d);
}

/** Lignes du panneau pour une entrée de l'espace `namespace`. */
export function infoRows(entry: Entry, namespace: string, format: Intl.DateTimeFormat = dateFormat): InfoRow[] {
  const where = `${namespace}/${entry.path}`;
  if (entry.kind === 'folder') {
    return [
      { label: 'Chemin', value: where },
      { label: 'Contenu', value: entry.count === 0 ? 'vide' : `${entry.count} fichier${entry.count > 1 ? 's' : ''}` },
      { label: 'Taille', value: formatSize(entry.size) },
      { label: 'Dernière modification', value: formatDate(entry.updatedAt, format) },
    ];
  }
  const f = entry.file!;
  return [
    { label: 'Chemin', value: where },
    { label: 'Type', value: f.content_type || 'inconnu' },
    { label: 'Taille', value: `${formatSize(f.size)} (${f.size.toLocaleString('fr-FR')} octets)` },
    { label: 'Créé', value: formatDate(f.created_at, format) },
    { label: 'Modifié', value: formatDate(f.updated_at, format) },
    { label: 'Déposé par', value: f.uploaded_by_email || '—' },
  ];
}

/**
 * Adresse de l'interface qui rouvre `entry` : un dossier s'ouvre lui-même ;
 * un fichier ouvre son dossier, avec ce fichier sélectionné.
 * `baseUri` : `document.baseURI` (préfixe de l'app compris, ex. https://d/storage/).
 */
export function entryLink(baseUri: string, namespace: string, entry: Entry): string {
  const segments = entry.path.split('/');
  const folder = entry.kind === 'folder' ? segments : segments.slice(0, -1);
  const route = [namespace, ...folder].map(encodeURIComponent).join('/');
  const url = new URL(route, baseUri.endsWith('/') ? baseUri : `${baseUri}/`);
  if (entry.kind === 'file') url.searchParams.set(SELECT_PARAM, segments[segments.length - 1]);
  return url.toString();
}
