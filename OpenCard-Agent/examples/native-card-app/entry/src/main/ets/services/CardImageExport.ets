import common from '@ohos.app.ability.common';
import fs from '@ohos.file.fs';
import picker from '@ohos.file.picker';
import image from '@ohos.multimedia.image';

export async function saveCardPng(
  context: common.UIAbilityContext,
  pixels: image.PixelMap,
  name: string
): Promise<boolean> {
  const packer = image.createImagePacker();
  const options = new picker.DocumentSaveOptions();
  options.newFileNames = [name];
  options.fileSuffixChoices = ['PNG | .png'];
  try {
    const png = await packer.packToData(pixels, { format: 'image/png', quality: 100 });
    const locations = await new picker.DocumentViewPicker(context).save(options);
    if (locations.length === 0) {
      return false;
    }
    const file = await fs.open(locations[0], fs.OpenMode.READ_WRITE | fs.OpenMode.TRUNC);
    try {
      const bytesWritten = await fs.write(file.fd, png);
      if (bytesWritten !== png.byteLength) {
        throw new Error('Incomplete PNG write');
      }
    } finally {
      await fs.close(file);
    }
    return true;
  } finally {
    await packer.release();
  }
}
