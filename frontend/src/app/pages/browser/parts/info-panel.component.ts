import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { A11yModule } from '@angular/cdk/a11y';

import { BrowserStore } from '../browser.store';
import { infoRows } from '../logic/info';
import { IconComponent } from './icon.component';

/** Panneau « Informations » d'un élément : dialogue, fermé par Échap, le fond ou « Fermer ». */
@Component({
  selector: 'app-info-panel',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [A11yModule, IconComponent],
  template: `
    @if (store.infoEntry(); as e) {
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="info-title" (click)="store.closeInfo()">
        <div class="card" cdkTrapFocus cdkTrapFocusAutoCapture (click)="$event.stopPropagation()">
          <h3 id="info-title">
            <app-icon [name]="e.kind === 'folder' ? 'folder' : 'file'" />
            <span class="title">{{ e.name }}</span>
          </h3>
          <dl>
            @for (row of rows(); track row.label) {
              <dt>{{ row.label }}</dt>
              <dd [class.mono]="row.label === 'Chemin'">{{ row.value }}</dd>
            }
          </dl>
          @if (e.pending) {
            <p class="hint">Dossier créé ici et encore vide : il n'existe pas encore côté serveur.</p>
          }
          <div class="actions">
            @if (!e.pending) {
              <button type="button" class="btn" data-action="info-copy-link" (click)="store.copyLink(e)">
                <app-icon name="link" /> Copier le lien
              </button>
            }
            @if (e.kind === 'file' || e.count > 0) {
              <button type="button" class="btn" data-action="info-download" (click)="store.download([e])">
                <app-icon name="download" /> Télécharger
              </button>
            }
            <button type="button" class="btn primary" (click)="store.closeInfo()" cdkFocusInitial>Fermer</button>
          </div>
          <p class="hint">Le lien rouvre cet élément dans storage ; il faut être connecté et avoir accès à l'espace.</p>
        </div>
      </div>
    }
  `,
  styles: [`
    .modal {
      position: fixed; inset: 0; z-index: 50;
      display: flex; align-items: center; justify-content: center;
      padding: var(--space-4);
      background: color-mix(in srgb, var(--text) 45%, transparent);
    }
    .card {
      width: min(520px, 100%); max-height: calc(100vh - 2 * var(--space-4)); overflow: auto;
      display: flex; flex-direction: column; gap: var(--space-3);
      padding: var(--space-5); border-radius: var(--radius-md);
      background: var(--card); color: var(--text); border: 1px solid var(--border);
    }
    h3 { display: flex; align-items: center; gap: var(--space-2); margin: 0; font-size: var(--text-lg); min-width: 0; }
    .title { overflow-wrap: anywhere; }
    dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: var(--space-2) var(--space-4); margin: 0; font-size: var(--text-sm); }
    dt { color: var(--text-mute); }
    dd { margin: 0; overflow-wrap: anywhere; }
    .mono { font-family: var(--font-mono); }
    .hint { margin: 0; color: var(--text-mute); font-size: var(--text-xs); }
    .actions { display: flex; flex-wrap: wrap; gap: var(--space-2); justify-content: flex-end; }
    .btn {
      display: inline-flex; align-items: center; justify-content: center; gap: var(--space-2);
      min-height: 44px; padding: 0 var(--space-4);
      border: 1px solid var(--border); border-radius: var(--radius-sm);
      background: var(--card); color: var(--text);
      font: inherit; font-weight: 600; font-size: var(--text-sm); cursor: pointer;
    }
    .btn.primary { background: var(--accent); color: var(--accent-on); border-color: transparent; }
    @media (max-width: 899px) {
      .modal { align-items: flex-end; padding: 0; }
      .card { width: 100%; border-radius: var(--radius-md) var(--radius-md) 0 0; }
      dl { grid-template-columns: minmax(0, 1fr); gap: 0; }
      dd { margin-bottom: var(--space-2); }
    }
  `],
})
export class InfoPanelComponent {
  protected store = inject(BrowserStore);
  protected readonly rows = computed(() => {
    const e = this.store.infoEntry();
    return e ? infoRows(e, this.store.namespace()) : [];
  });
}
