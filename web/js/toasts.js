import { element } from './format.js';

const VISIBLE_MS = 5000;
const MOST = 3;

/** A short message at the bottom of the page. `kind` is "info" or "error". */
export function showToast(text, kind = 'info') {
  const box = document.getElementById('toasts');
  const last = box.lastElementChild;
  if (last?.dataset.text === text) last.remove(); // the same message twice only needs one box
  const toast = element('div', `toast toast-${kind}`, text);
  toast.dataset.text = text;
  box.append(toast);
  while (box.children.length > MOST) box.firstElementChild.remove();
  setTimeout(() => toast.remove(), VISIBLE_MS);
}
