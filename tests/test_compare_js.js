// The page reimplements the classification in the browser, so it is tested too.
// Run: node tests/test_compare_js.js
const assert = require("node:assert");

let passed = 0;

function check(name, run) {
  try {
    run();
    passed += 1;
  } catch (error) {
    console.error(`FAIL ${name}`);
    console.error(error.message);
    process.exitCode = 1;
  }
}

function file(path, digest = "a".repeat(12), size = 1) {
  return { path, digest, size };
}

(async () => {
  const { classify, isClean, holds } = await import("../docs/compare.js");

  check("two identical folders are clean", () => {
    const result = classify([file("a.txt"), file("b.txt", "b".repeat(12))], [file("a.txt"), file("b.txt", "b".repeat(12))]);
    assert.equal(result.same, 2);
    assert.ok(isClean(result));
  });

  check("a new path is added", () => {
    const result = classify([file("a.txt")], [file("a.txt"), file("new.txt", "b".repeat(12))]);
    assert.deepEqual(result.added, ["new.txt"]);
    assert.equal(isClean(result), false);
  });

  check("a path that did not arrive is missing", () => {
    const result = classify([file("a.txt"), file("gone.txt", "b".repeat(12))], [file("a.txt")]);
    assert.deepEqual(result.removed, ["gone.txt"]);
  });

  check("different bytes are a change", () => {
    const result = classify([file("a.txt", "a".repeat(12))], [file("a.txt", "c".repeat(12))]);
    assert.deepEqual(result.changed, ["a.txt"]);
  });

  check("the same bytes with a new size are still the same file", () => {
    const result = classify([file("a.txt", "a".repeat(12), 10)], [file("a.txt", "a".repeat(12), 10)]);
    assert.equal(result.same, 1);
  });

  check("a rename is one move, not a loss and an arrival", () => {
    const result = classify([file("old.txt", "d".repeat(12))], [file("new.txt", "d".repeat(12))]);
    assert.deepEqual(result.moved, [["old.txt", "new.txt"]]);
    assert.deepEqual(result.removed, []);
    assert.deepEqual(result.added, []);
  });

  check("a move still means the copy is not the same tree", () => {
    const result = classify([file("old.txt", "d".repeat(12))], [file("new.txt", "d".repeat(12))]);
    assert.equal(isClean(result), false);
  });

  check("two identical files gone and one arrived is not called a move", () => {
    const result = classify([file("one.txt", "e".repeat(12)), file("two.txt", "e".repeat(12))], [file("three.txt", "e".repeat(12))]);
    assert.deepEqual(result.moved, []);
    assert.deepEqual(result.removed, ["one.txt", "two.txt"]);
    assert.deepEqual(result.added, ["three.txt"]);
  });

  check("one empty file for one empty file is a move", () => {
    const empty = "e3b0c44298fc";
    const result = classify([file("one.txt", empty, 0)], [file("two.txt", empty, 0)]);
    assert.deepEqual(result.moved, [["one.txt", "two.txt"]]);
  });

  check("a changed file is never the source of a move", () => {
    const result = classify([file("a.txt", "a".repeat(12))], [file("a.txt", "b".repeat(12)), file("b.txt", "a".repeat(12))]);
    assert.deepEqual(result.changed, ["a.txt"]);
    assert.deepEqual(result.added, ["b.txt"]);
    assert.deepEqual(result.moved, []);
  });

  check("holds counts the files that match byte for byte", () => {
    const before = [file("a.txt"), file("b.txt", "b".repeat(12)), file("c.txt", "c".repeat(12))];
    const after = [file("a.txt"), file("b.txt", "z".repeat(12)), file("c.txt", "c".repeat(12))];
    assert.deepEqual(holds(before, after), { matched: 2, total: 3 });
  });

  check("holds is zero when nothing survived", () => {
    assert.deepEqual(holds([file("a.txt")], []), { matched: 0, total: 1 });
  });

  check("lists come out in path order", () => {
    const result = classify([], [file("z.txt"), file("a.txt"), file("m.txt")]);
    assert.deepEqual(result.added, ["a.txt", "m.txt", "z.txt"]);
  });

  check("several kinds of difference are counted apart", () => {
    const result = classify(
      [file("keep.txt"), file("edit.txt", "a".repeat(12)), file("gone.txt", "b".repeat(12))],
      [file("keep.txt"), file("edit.txt", "c".repeat(12)), file("fresh.txt", "d".repeat(12))]
    );
    assert.equal(result.same, 1);
    assert.deepEqual(result.changed, ["edit.txt"]);
    assert.deepEqual(result.removed, ["gone.txt"]);
    assert.deepEqual(result.added, ["fresh.txt"]);
  });

  check("an empty folder compared with itself is clean", () => {
    assert.ok(isClean(classify([], [])));
  });

  if (process.exitCode) {
    console.error(`browser engine: ${passed} checks passed, some failed`);
  } else {
    console.log(`browser engine: ${passed} checks passed`);
  }
})();
