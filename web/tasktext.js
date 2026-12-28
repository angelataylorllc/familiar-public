function listFinished(item) {
  return item.total > 0 && item.done === item.total;
}

function openFirst(items) {
  // File order is the order to accomplish them. A finished row drops below
  // every row that still has open work. The sort is stable, so each group
  // keeps that file order.
  return items.slice().sort((a, b) => {
    return (listFinished(a) ? 1 : 0) - (listFinished(b) ? 1 : 0);
  });
}

// Same title rule as plain_title in agent/digest.py. tests/title_cases.json
// is the shared contract, so a comma clause stays in the title.
function plainItemTitle(title) {
  const match = String(title).match(/^Items \d+[–-]\d+(?:,\s*([^:]+))?:\s*(.+)$/i);
  if (!match) return null;
  let action = match[2].trim();
  if (!action) return null;
  action = action.charAt(0).toUpperCase() + action.slice(1);
  const clause = (match[1] || "").trim().replace(/\.$/, "");
  if (!clause) return action;
  return action.replace(/\.$/, "") + " for the " + clause + ".";
}

function stripItemBatches(text) {
  const raw = String(text);
  const trimmed = raw.trim();
  const plain = plainItemTitle(trimmed);
  if (plain !== null) return raw.replace(trimmed, plain);
  return raw
    .replace(/Items \d+[–-]\d+(?:,\s*[^:]+)?:\s*/gi, "")
    .replace(/Items \d+[–-]\d+\s+/gi, "")
    .replace(/(^|[.!?]\s+)([a-z])/g, (lead, boundary, letter) => boundary + letter.toUpperCase());
}

function batchDisplay(title) {
  const cleaned = String(title)
    .replace(/\[\[[^\]]+\]\]/g, "")
    .replace(/[ \t]{2,}/g, " ")
    .trim();
  const match = cleaned.match(/^Items (\d+)[–-](\d+)(?:,\s*)?(.*?):\s*(.*)$/);
  if (!match) return { text: cleaned, total: "" };
  const setName = match[3].trim();
  const action = match[4].trim();
  const kind = /title|tag/i.test(action)
    ? "with titles and tags"
    : /list|product/i.test(action)
      ? "products listed"
      : "designs";
  return {
    text: setName ? setName + ": " + action : action,
    total: "(total " + match[2] + " " + kind + ")",
  };
}
