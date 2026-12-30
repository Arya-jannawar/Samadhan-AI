const grid = 8;
const windowSizes = [1, 0.9, 0.75, 0.6, 0.45];
const offsets = [0, 0.25, 0.5, 0.75, 1];

export type Photo = { digest: string; tiles: Uint8Array[]; whole: Uint8Array };

function distance(a: Uint8Array, b: Uint8Array) {
  return a.reduce((sum, value, index) => sum + Math.abs(value - b[index]), 0) / a.length;
}

function detailed(sample: Uint8Array) {
  return Math.max(...sample) - Math.min(...sample) >= 30;
}

export function comparePhotos(before: Photo, after: Photo) {
  const comparable = detailed(before.whole) && detailed(after.whole);
  const sameScene = comparable && distance(before.whole, after.whole) <= 5;
  const crop = comparable && !sameScene && (
    before.tiles.some(tile => detailed(tile) && distance(tile, after.whole) <= 5)
    || after.tiles.some(tile => detailed(tile) && distance(tile, before.whole) <= 5)
  );
  return {
    similarity: before.digest === after.digest ? "exact" : sameScene ? "near" : crop ? "crop" : "uncertain",
    comparable,
    changedTiles: before.whole.filter((level, index) => Math.abs(level - after.whole[index]) >= 28).length,
  } as const;
}

export async function describePhoto(file: File): Promise<Photo> {
  if (!["image/jpeg", "image/png"].includes(file.type) || file.size > 8 * 1024 * 1024) {
    throw new Error("Select a JPEG or PNG up to 8 MB.");
  }
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    if (bitmap.width < 80 || bitmap.height < 80 || bitmap.width * bitmap.height > 24_000_000) {
      throw new Error("Select a photo between 80 × 80 pixels and 24 megapixels.");
    }
    const canvas = document.createElement("canvas");
    canvas.width = grid;
    canvas.height = grid;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) throw new Error("Local image comparison is unavailable.");
    function sample(x: number, y: number, width: number, height: number) {
      if (!ctx) throw new Error("Local image comparison is unavailable.");
      ctx.fillStyle = "white";
      ctx.fillRect(0, 0, grid, grid);
      ctx.drawImage(bitmap, x, y, width, height, 0, 0, grid, grid);
      const pixels = ctx.getImageData(0, 0, grid, grid).data;
      return Uint8Array.from({ length: grid * grid }, (_, i) =>
        Math.round(pixels[i * 4] * 0.299 + pixels[i * 4 + 1] * 0.587 + pixels[i * 4 + 2] * 0.114));
    }
    const tiles: Uint8Array[] = [];
    for (const scale of windowSizes.slice(1)) {
      const width = bitmap.width * scale;
      const height = bitmap.height * scale;
      for (const x of offsets) {
        for (const y of offsets) {
          tiles.push(sample(x * (bitmap.width - width), y * (bitmap.height - height), width, height));
        }
      }
    }
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
    return {
      digest: Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join(""),
      tiles,
      whole: sample(0, 0, bitmap.width, bitmap.height),
    };
  } finally {
    bitmap.close();
  }
}
