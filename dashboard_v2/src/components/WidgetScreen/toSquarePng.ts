/** The middle square of a picture, shrunk to what the chat header needs. */
export async function toSquarePng(file: File, size = 128): Promise<string> {
  const image = await createImageBitmap(file).catch(() => {
    throw new Error("That file isn't a picture this browser can read.");
  });
  const side = Math.min(image.width, image.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  canvas
    .getContext("2d")!
    .drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, size, size);
  return canvas.toDataURL("image/png");
}
