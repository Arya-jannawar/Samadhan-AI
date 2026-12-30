import { expect, it } from "vitest";
import { comparePhotos, type Photo } from "../photoComparison";

function photo(digest: string, whole: Uint8Array, tiles: Uint8Array[] = []): Photo {
  return { digest, whole, tiles };
}

const pattern = Uint8Array.from({ length: 64 }, (_, index) => index % 2 ? 174 : 62);
const other = Uint8Array.from({ length: 64 }, (_, index) => index % 2 ? 62 : 174);

it("separates exact reuse, visual matches, and possible crops", () => {
  const original = photo("original", pattern, [other]);
  expect(comparePhotos(original, photo("original", pattern)).similarity).toBe("exact");
  const reencoded = photo("encoded", pattern.map(level => level + 2));
  expect(comparePhotos(original, reencoded).similarity).toBe("near");
  expect(comparePhotos(original, photo("crop", other)).similarity).toBe("crop");
});

it("reports visual differences and avoids claiming a match for low-contrast images", () => {
  expect(comparePhotos(photo("before", pattern), photo("after", other))).toEqual({
    similarity: "uncertain", comparable: true, changedTiles: 64,
  });
  const flat = new Uint8Array(64).fill(100);
  expect(comparePhotos(photo("first", flat), photo("second", flat))).toEqual({
    similarity: "uncertain", comparable: false, changedTiles: 0,
  });
});
