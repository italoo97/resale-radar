import assert from "node:assert/strict";
import { describe, it } from "node:test";

function isFresh(prevPrice, buyPrice) {
  if (prevPrice == null) return true;
  return buyPrice < prevPrice;
}

describe("realert dedupe", () => {
  it("primeiro alerta é fresh", () => {
    assert.equal(isFresh(null, 100), true);
  });

  it("mesmo preço dentro da janela não é fresh", () => {
    assert.equal(isFresh(100, 100), false);
  });

  it("queda de preço reabre alerta", () => {
    assert.equal(isFresh(100, 90), true);
  });
});
