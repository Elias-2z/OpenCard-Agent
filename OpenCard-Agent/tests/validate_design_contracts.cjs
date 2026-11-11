/* Design-contract checks only. Does not invoke models, compile ArkTS, or claim runtime compatibility. */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '..');
const schemaDir = path.join(root, 'schemas/v0.1');
const exampleDir = path.join(root, 'schemas/examples/v0.1');
const ajvModule = process.env.OPENCARD_AJV2020_MODULE || '/Applications/DevEco-Studio.app/Contents/tools/hvigor/hvigor-ohos-plugin/node_modules/ajv/dist/2020.js';
const Ajv2020 = require(ajvModule).default;
const ajv = new Ajv2020({allErrors: true, strict: true, strictRequired: false});
const read = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const schemas = new Map();
for (const file of fs.readdirSync(schemaDir).filter(x => x.endsWith('.schema.json'))) {
  const schema = read(path.join(schemaDir, file));
  if (!ajv.validateSchema(schema)) throw new Error(JSON.stringify(ajv.errors));
  ajv.addSchema(schema); schemas.set(file, schema);
}
for (const schema of schemas.values()) ajv.getSchema(schema.$id);
const index = read(path.join(exampleDir, 'index.json'));
const card = read(path.join(exampleDir, 'card-spec.json'));
function layoutErrors(layout, spec) {
  const errors = [];
  const fields = new Map(spec.data.fields.map(x => [x.id, x]));
  const info = new Map(spec.information.map(x => [x.id, x]));
  const sizes = layout.variants.map(x => x.size);
  if (new Set(sizes).size !== sizes.length || [...sizes].sort().join() !== [...spec.sizes].sort().join()) errors.push('SIZE_COVERAGE_MISMATCH');
  const ids = new Set();
  for (const variant of layout.variants) {
    const covered = new Set(); let count = 0;
    function visit(node, depth) {
      count++;
      if (ids.has(node.id)) errors.push('DUPLICATE_NODE_ID');
      ids.add(node.id);
      if (depth > 6) errors.push('LAYOUT_DEPTH_LIMIT');
      const bound = [node.field, node.valueField, node.maxField, node.assetField, node.value?.field].filter(Boolean);
      for (const field of bound) if (!fields.has(field)) errors.push('BINDING_NOT_FOUND');
      if (node.informationId) {
        const item = info.get(node.informationId);
        if (!item) errors.push('INFORMATION_NOT_FOUND');
        else if (node.type !== item.kind || item.fieldIds.length !== bound.length || item.fieldIds.some(x => !bound.includes(x))) errors.push('INFORMATION_BINDING_MISMATCH');
        else covered.add(item.id);
      }
      for (const child of node.children || []) visit(child, depth + 1);
    }
    visit(variant.root, 1);
    if (count > 64) errors.push('LAYOUT_NODE_LIMIT');
    for (const item of spec.information) {
      if (item.requiredIn.includes(variant.size) && !covered.has(item.id)) errors.push('REQUIRED_INFORMATION_MISSING');
      if (!covered.has(item.id) && !variant.omittedInformation.some(x => x.informationId === item.id)) errors.push('OMISSION_NOT_RECORDED');
    }
    for (const omission of variant.omittedInformation) if (info.get(omission.informationId)?.requiredIn.includes(variant.size)) errors.push('REQUIRED_INFORMATION_OMITTED');
  }
  return [...new Set(errors)];
}
let refCount=0;
function checkRefs(value) {
  if (!value || typeof value !== 'object') return;
  if (value.artifactId && value.sha256 && value.path) {
    const filename = path.resolve(exampleDir, value.path);
    if (!filename.startsWith(exampleDir + path.sep)) throw new Error('Unsafe fixture ref: '+value.path);
    const actual=crypto.createHash('sha256').update(fs.readFileSync(filename)).digest('hex');
    if (actual !== value.sha256) throw new Error('Reference hash mismatch: '+value.path);
    refCount++;
  }
  for (const child of Object.values(value)) checkRefs(child);
}
for (const fixture of index.positive) {
  const data=read(path.join(exampleDir,fixture.path));
  const validate=ajv.getSchema(schemas.get(fixture.schema).$id);
  if (!validate(data)) throw new Error(fixture.path+': '+JSON.stringify(validate.errors));
  checkRefs(data);
}
const errors=layoutErrors(read(path.join(exampleDir,'layout-spec.json')),card);
if(errors.length)throw new Error('Positive layout: '+errors);
for(const fixture of index.negative){
  const data=read(path.join(exampleDir,fixture.path));
  const validate=ajv.getSchema(schemas.get(fixture.schema).$id);
  const valid=validate(data);
  if(fixture.layer==='schema') {
    if(valid)throw new Error('Negative schema fixture accepted: '+fixture.path);
  } else {
    if(!valid)throw new Error('Semantic fixture unexpectedly fails Schema: '+fixture.path);
    const errors=layoutErrors(data,card);
    if(!errors.includes(fixture.expectedCode)) throw new Error(fixture.path+': expected '+fixture.expectedCode+', got '+errors);
  }
}
console.log(JSON.stringify({status:'PASS',schemaCount:schemas.size,positiveSchemaFixtures:index.positive.length,negativeFixtures:index.negative.length,artifactReferencesChecked:refCount,positiveLayoutSemanticCheck:'PASS',validator:'Ajv 8.18.0 / Draft 2020-12',scope:'Contract validation only. No Agent, ArkTS build, preview or device execution.'},null,2));
