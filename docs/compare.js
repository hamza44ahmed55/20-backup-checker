// The same rules the Python side uses, small enough to read in one sitting.
// A file that vanished from one path and appeared at another with the same bytes
// is one move, not one loss and one arrival, but only when the pairing is certain:
// exactly one file gone and exactly one arrived with that fingerprint.

export function classify(before, after) {
  const oldByPath = new Map(before.map((file) => [file.path, file]));
  const newByPath = new Map(after.map((file) => [file.path, file]));
  const result = { added: [], removed: [], changed: [], moved: [], same: 0 };
  for (const path of [...new Set([...oldByPath.keys(), ...newByPath.keys()])].sort()) {
    const was = oldByPath.get(path);
    const now = newByPath.get(path);
    if (!was) {
      result.added.push(path);
      continue;
    }
    if (!now) {
      result.removed.push(path);
      continue;
    }
    if (was.digest !== now.digest) {
      result.changed.push(path);
      continue;
    }
    result.same += 1;
  }
  pairMoves(result, oldByPath, newByPath);
  return result;
}

function pairMoves(result, oldByPath, newByPath) {
  const gone = group(result.removed, oldByPath);
  const arrived = group(result.added, newByPath);
  const moves = [];
  for (const [digest, paths] of gone) {
    const targets = arrived.get(digest) || [];
    if (paths.length !== 1 || targets.length !== 1) continue;
    moves.push([paths[0], targets[0]]);
  }
  moves.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  for (const [from, to] of moves) {
    result.moved.push([from, to]);
    result.removed = result.removed.filter((path) => path !== from);
    result.added = result.added.filter((path) => path !== to);
  }
}

function group(paths, byPath) {
  const grouped = new Map();
  for (const path of paths) {
    const file = byPath.get(path);
    if (!file || !file.digest) continue;
    if (!grouped.has(file.digest)) grouped.set(file.digest, []);
    grouped.get(file.digest).push(path);
  }
  return grouped;
}

export function isClean(result) {
  return result.added.length === 0 && result.removed.length === 0 && result.changed.length === 0 && result.moved.length === 0;
}

export function holds(before, after) {
  const newByPath = new Map(after.map((file) => [file.path, file]));
  let matched = 0;
  for (const file of before) {
    const now = newByPath.get(file.path);
    if (now && now.digest === file.digest) matched += 1;
  }
  return { matched, total: before.length };
}
