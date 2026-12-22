// Builds elements. h('button.go', { onclick: start }, 'Start')

export function h(what, props = {}, ...children) {
  const [tag, ...classes] = what.split('.');
  const element = document.createElement(tag || 'div');
  if (classes.length) element.className = classes.join(' ');
  for (const [name, value] of Object.entries(props)) {
    if (name in element && !name.startsWith('aria')) element[name] = value;
    else if (value !== null && value !== undefined && value !== false) element.setAttribute(name, value === true ? '' : value);
  }
  fill(element, ...children);
  return element;
}

// Replaces what is in an element. Children that are null or false are left out.
export function fill(element, ...children) {
  element.replaceChildren(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
}

export const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function duration(seconds) {
  if (seconds >= 90) return `about ${Math.round(seconds / 60)} minutes`;
  if (seconds > 50) return 'about a minute';
  if (seconds > 8) return `about ${Math.ceil(seconds / 5) * 5} seconds`;
  return 'a few seconds';
}
