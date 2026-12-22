// Short sounds made by the browser itself, so there are no audio files to load.

import { SOUND } from './settings.js';

const STORAGE_KEY = 'market-sound';

function readChoice() {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'on';
  } catch {
    return false; // storage can be blocked, then sound simply starts off
  }
}

export class Sounds {
  constructor(button) {
    this.button = button;
    this.on = readChoice();
    this.lastPlayed = {};
    button.addEventListener('click', () => {
      this.on = !this.on;
      try {
        localStorage.setItem(STORAGE_KEY, this.on ? 'on' : 'off');
      } catch { /* the choice only lasts until a reload */ }
      this.#showState();
      if (this.on) {
        this.#wake();
        this.#tick(true); // so you hear that it works
      } else {
        this.context?.suspend(); // also cuts off a sound that is still playing
      }
    });
    // Browsers only allow sound after you clicked or typed something on the page.
    for (const type of ['pointerdown', 'keydown']) {
      document.addEventListener(type, () => this.on && this.#wake(), { capture: true });
    }
    this.#showState();
  }

  /** Play what happened in one frame. */
  play({ newEvents, newBigTrades }) {
    if (!this.on || this.context?.state !== 'running') return;
    const mine = newEvents.filter((e) => e.kind === 'player').pop();
    if (mine) this.#once('mine', () => this.#tick(mine.side === 'buy'));
    const news = newEvents.filter((e) => e.kind === 'news').pop();
    if (news) this.#once('news', () => this.#chime(news.side === 'buy'));
    const whale = Math.max(0, ...newBigTrades.filter((t) => t.group === 'whale').map((t) => t.size));
    if (whale) this.#once('whale', () => this.#thud(whale));
  }

  /** At 20x many things happen at once. A short pause per sound keeps it from becoming noise. */
  #once(name, make) {
    const now = performance.now();
    if (now - (this.lastPlayed[name] ?? -Infinity) < SOUND.pauseMs) return;
    this.lastPlayed[name] = now;
    make();
  }

  #wake() {
    this.context ??= new AudioContext();
    if (this.context.state === 'suspended') this.context.resume();
  }

  #showState() {
    this.button.setAttribute('aria-pressed', String(this.on));
    this.button.title = this.on ? 'Sound is on. Click to mute.' : 'Sound is off. Click to hear your trades, whales and news.';
  }

  #tick(isBuy) {
    this.#note({ from: isBuy ? 1250 : 900, seconds: 0.07, type: 'triangle', volume: 0.5 });
  }

  /** Bigger trades sound deeper, louder and longer. */
  #thud(size) {
    const [light, heavy] = SOUND.whaleSizes;
    const weight = Math.max(0, Math.min(1, Math.log(size / light) / Math.log(heavy / light)));
    this.#note({ from: 150 - 50 * weight, to: 42, seconds: 0.2 + 0.3 * weight, type: 'sine', volume: 0.5 + 0.5 * weight });
  }

  #chime(isGood) {
    const notes = isGood ? [523, 659, 784] : [523, 440, 349]; // up for good news, down for bad news
    notes.forEach((from, i) => this.#note({ from, delay: i * 0.12, seconds: 0.4, type: 'sine', volume: 0.35 }));
  }

  #note({ from, to = from, delay = 0, seconds, type, volume }) {
    const start = this.context.currentTime + delay;
    const tone = this.context.createOscillator();
    const level = this.context.createGain();
    tone.type = type;
    tone.frequency.setValueAtTime(from, start);
    tone.frequency.exponentialRampToValueAtTime(to, start + seconds);
    // Fade in and out, because a sudden start or stop makes a click.
    level.gain.setValueAtTime(0.0001, start);
    level.gain.exponentialRampToValueAtTime(volume * SOUND.volume, start + 0.006);
    level.gain.exponentialRampToValueAtTime(0.0001, start + seconds);
    tone.connect(level).connect(this.context.destination);
    tone.start(start);
    tone.stop(start + seconds + 0.02);
  }
}
