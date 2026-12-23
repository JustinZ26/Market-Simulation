import { BUTTONS } from './settings.js';

const calmMotion = matchMedia('(prefers-reduced-motion: reduce)');
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

/**
 * A button that shows what happened to your click: sending, then done or refused.
 * After a success it ignores clicks for a moment, so a double click cannot do the same thing twice.
 */
export class ActionButton {
  constructor(button) {
    this.button = button;
    this.text = button.querySelector('.button-label') ?? button; // keeps an icon next to the label
    this.label = this.text.textContent;
    this.busy = false;
  }

  /** The normal text. While the button shows a result, the new text waits for its turn. */
  setLabel(label) {
    this.label = label;
    if (!this.busy) this.#show(label);
  }

  /** `action` returns a promise that is true when the server accepted it. */
  async run(action, { done, cooldownMs, countdown = false }) {
    if (this.busy) return;
    this.busy = true;
    // Not `disabled`, because that would take the keyboard focus away.
    this.button.setAttribute('aria-disabled', 'true');
    this.button.dataset.state = 'sending';
    if (await action()) await this.#coolDown(done, cooldownMs, countdown);
    else this.#shake();
    this.busy = false;
    this.button.removeAttribute('aria-disabled');
    delete this.button.dataset.state;
    this.#show(this.label);
  }

  async #coolDown(done, cooldownMs, countdown) {
    this.button.style.setProperty('--cooldown', `${cooldownMs}ms`);
    this.button.dataset.state = 'done';
    if (!countdown) {
      this.#show(`${done} ✓`);
      await wait(cooldownMs);
      return;
    }
    for (let left = cooldownMs; left > 0; left -= 1000) {
      this.#show(`${done} ✓ ${Math.ceil(left / 1000)}s`);
      await wait(Math.min(1000, left));
    }
  }

  #shake() {
    if (calmMotion.matches) return;
    const moves = [0, -4, 4, -3, 3, 0].map((x) => ({ transform: `translateX(${x}px)` }));
    this.button.animate(moves, { duration: BUTTONS.shakeMs });
  }

  #show(text) {
    if (this.text.textContent !== text) this.text.textContent = text;
  }
}
