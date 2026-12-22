import { element, formatSize } from './format.js';

/** Small buttons that fill in a common size. */
export function presetButtons(box, sizes, onPick) {
  box.replaceChildren(...sizes.map((size) => {
    const button = element('button', '', formatSize(size));
    button.type = 'button';
    button.addEventListener('click', () => onPick(size));
    return button;
  }));
}
