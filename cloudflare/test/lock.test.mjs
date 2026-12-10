import assert from "node:assert/strict";
import { describe, it } from "node:test";

function isLockActive(lock, now = new Date()) {
  if (!lock) return false;
  return Date.parse(lock.expires_at) > now.getTime();
}

describe("cycle lock", () => {
  it("expirado não bloqueia", () => {
    const lock = {
      holder: "a",
      locked_at: "2020-01-01T00:00:00.000Z",
      expires_at: "2020-01-01T00:01:00.000Z",
    };
    assert.equal(isLockActive(lock, new Date("2020-01-01T00:02:00.000Z")), false);
  });

  it("ativo bloqueia segundo tick", () => {
    const now = new Date("2020-01-01T00:00:30.000Z");
    const lock = {
      holder: "a",
      locked_at: "2020-01-01T00:00:00.000Z",
      expires_at: "2020-01-01T00:55:00.000Z",
    };
    assert.equal(isLockActive(lock, now), true);
  });
});
