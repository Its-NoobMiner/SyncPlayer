/* Bounded glass cards with independent lifetimes and animated stack movement. */
export function createNotices(stack, dismissLabel) {
  const timers = new WeakMap();
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const positions = () => new Map([...stack.children].map(el => [el, el.getBoundingClientRect().top]));
  const reflow = before => {
    if (reduced()) return;
    for (const [el, top] of before) {
      if (!el.isConnected) continue;
      const delta = top - el.getBoundingClientRect().top;
      if (delta) el.animate([{ translate: `0 ${delta}px` }, { translate: '0 0' }], { duration: 260, easing: 'cubic-bezier(.2,.8,.2,1)' });
    }
  };
  const remove = el => {
    const before = positions();
    clearTimeout(timers.get(el));
    el.remove();
    reflow(before);
  };
  return (message, type = 'info') => {
    if (!stack) return;
    const before = positions();
    let el = [...stack.children].find(item => item.dataset.message === message && item.dataset.type === type);
    if (!el) {
      el = document.createElement('div');
      el.className = `toast glass-toast ${type}`;
      el.dataset.message = message;
      el.dataset.type = type;
      el.setAttribute('role', 'status');
      const text = document.createElement('span');
      text.textContent = message;
      const close = document.createElement('button');
      close.type = 'button';
      close.textContent = '×';
      close.setAttribute('aria-label', dismissLabel());
      close.onclick = () => remove(el);
      el.append(text, close);
      stack.prepend(el);
    } else {
      clearTimeout(timers.get(el));
      stack.prepend(el);
    }
    while (stack.childElementCount > 3) remove(stack.lastElementChild);
    reflow(before);
    timers.set(el, setTimeout(() => remove(el), 6000));
  };
}
