import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';

import { BrowserStore } from '../browser.store';
import { formatSize } from '../logic/entries';

/** Progression du téléchargement en cours (fichier seul ou archive), avec « Annuler ». */
@Component({
  selector: 'app-transfer-bar',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (store.transfer(); as t) {
      <div class="bar" role="status" data-test="transfer">
        <div class="text">
          <span class="label">{{ t.label }}</span>
          <span class="detail">
            @if (t.count > 1) { fichier {{ t.index }} sur {{ t.count }} · }
            {{ size(t.loaded) }} sur {{ size(t.total) }}
          </span>
          <progress [value]="t.loaded" [max]="t.total || 1" [attr.aria-label]="'Progression : ' + percent() + ' %'"></progress>
        </div>
        <button type="button" class="cancel" (click)="store.cancelTransfer()">Annuler</button>
      </div>
    }
  `,
  styles: [`
    .bar {
      position: fixed; right: var(--space-5); bottom: var(--space-5); z-index: 45;
      display: flex; align-items: center; gap: var(--space-3);
      width: min(380px, calc(100vw - 2 * var(--space-4)));
      padding: var(--space-3) var(--space-2) var(--space-3) var(--space-4);
      border-radius: var(--radius-sm); border: 1px solid var(--border);
      background: var(--card); color: var(--text); font-size: var(--text-sm);
      box-shadow: 0 8px 24px color-mix(in srgb, var(--text) 20%, transparent);
    }
    .text { display: flex; flex-direction: column; gap: var(--space-1); flex: 1; min-width: 0; }
    .label { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .detail { color: var(--text-mute); font-size: var(--text-xs); }
    progress { width: 100%; height: 6px; accent-color: var(--accent); }
    .cancel {
      min-height: 44px; min-width: 44px; padding: 0 var(--space-3);
      border: none; background: none; color: var(--accent); font: inherit; font-weight: 700; cursor: pointer;
    }
    @media (max-width: 899px) { .bar { left: var(--space-4); right: var(--space-4); width: auto; bottom: var(--space-4); } }
  `],
})
export class TransferBarComponent {
  protected store = inject(BrowserStore);
  protected readonly size = formatSize;
  protected readonly percent = computed(() => {
    const t = this.store.transfer();
    return t && t.total ? Math.round((100 * t.loaded) / t.total) : 0;
  });
}
