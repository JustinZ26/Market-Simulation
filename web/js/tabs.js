/** Makes every tab list on the page work with the mouse and the arrow keys. */
export function setUpTabs(onChange) {
  for (const list of document.querySelectorAll('[role="tablist"]')) {
    const tabs = [...list.querySelectorAll('[role="tab"]')];
    const select = (chosen) => {
      for (const tab of tabs) {
        const active = tab === chosen;
        tab.setAttribute('aria-selected', String(active));
        tab.tabIndex = active ? 0 : -1;
        document.getElementById(tab.getAttribute('aria-controls')).hidden = !active;
      }
      onChange();
    };
    tabs.forEach((tab) => {
      tab.addEventListener('click', () => select(tab));
      tab.addEventListener('keydown', (event) => {
        const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
        if (!move) return;
        const usable = tabs.filter((other) => !other.hidden);
        const next = usable[(usable.indexOf(tab) + move + usable.length) % usable.length];
        select(next);
        next.focus();
      });
    });
  }
}
