// Wrap ordinary DOM text runs without touching their layout, colors, or names.
// Leave native editable text, SVG icon internals, and code alone.
const skip = 'grain-text, script, style, template, noscript, svg, input, select, option, textarea, [contenteditable], code, pre';
const safeClip = CSS.supports('-webkit-text-fill-color', 'transparent') &&
  (CSS.supports('background-clip', 'text') || CSS.supports('-webkit-background-clip', 'text'));
if (safeClip) {
  const eligible = (node) => node.nodeType === Node.TEXT_NODE && /\S/.test(node.data) &&
    node.parentElement && !node.parentElement.closest(skip);
  const wrap = (text) => {
    const ink = document.createElement('grain-text');
    text.replaceWith(ink);
    ink.append(text);
  };
  const wrapWithin = (root) => {
    if (eligible(root)) { wrap(root); return; }
    if (root.nodeType !== Node.ELEMENT_NODE || root.closest(skip)) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const pending = [];
    while (walker.nextNode()) if (eligible(walker.currentNode)) pending.push(walker.currentNode);
    pending.forEach(wrap);
  };
  wrapWithin(document.body);
  // Search results and reader labels are updated dynamically. Our own wrappers
  // and their children are excluded, so these mutations never re-wrap text.
  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      if (mutation.type === 'characterData') wrapWithin(mutation.target);
      else for (const added of mutation.addedNodes) if (added.isConnected) wrapWithin(added);
    }
  });
  observer.observe(document.body, {subtree: true, childList: true, characterData: true});
}
