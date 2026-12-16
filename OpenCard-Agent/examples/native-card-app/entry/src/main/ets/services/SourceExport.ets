import common from '@ohos.app.ability.common';
import fs from '@ohos.file.fs';
import picker from '@ohos.file.picker';
import { binaryRequest } from './BinaryClient';
import { sessionEpoch } from './AuthSession';
import { SourceBundle, workPath } from './WorksClient';

export async function saveWorkSource(context: common.UIAbilityContext, workId: string,
  expected: SourceBundle, valid: () => boolean, hap: boolean = false): Promise<boolean> {
  const epoch = sessionEpoch();
  const current = (): boolean => valid() && epoch === sessionEpoch();
  // Private bounded buffer, fully verified before presenting any save destination.
  const reply = await binaryRequest(workPath(workId) + (hap ? '/hap' : '/source'), false, current, hap);
  if (reply.data.byteLength !== expected.bytes || reply.sha256 !== expected.sha256 || !current()) {
    throw new Error('作品文件信息已变化，请刷新后重试。');
  }
  const options = new picker.DocumentSaveOptions();
  options.newFileNames = ['OpenCard-' + workId + (hap ? '.hap' : '.zip')];
  options.fileSuffixChoices = [hap ? 'HAP | .hap' : 'ZIP | .zip'];
  const locations = await new picker.DocumentViewPicker(context).save(options);
  if (!current()) { throw new Error('页面或登录已变化，未保存文件。'); }
  if (locations.length === 0) { return false; }
  // No asynchronous account switch between the final guard and the bounded write.
  const file = fs.openSync(locations[0], fs.OpenMode.READ_WRITE | fs.OpenMode.TRUNC);
  try {
    if (fs.writeSync(file.fd, reply.data) !== reply.data.byteLength) { throw new Error('源码文件保存不完整，请重试。'); }
  } finally { fs.closeSync(file); }
  return true;
}
