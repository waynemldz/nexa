// Text always goes in as text nodes: customers can write anything, including HTML.
export function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children.filter((child) => child !== null && child !== undefined));
  return node;
}

// WhatsApp's *bold* and _italic_.
export function formatted(text) {
  const fragment = document.createDocumentFragment();
  let position = 0;
  for (const match of text.matchAll(/(?<![\p{L}\p{N}])([*_])(?=\S)([^\n]+?)(?<=\S)\1(?![\p{L}\p{N}])/gu)) {
    fragment.append(text.slice(position, match.index));
    fragment.append(element(match[1] === '*' ? 'strong' : 'em', { textContent: match[2] }));
    position = match.index + match[0].length;
  }
  fragment.append(text.slice(position));
  return fragment;
}
