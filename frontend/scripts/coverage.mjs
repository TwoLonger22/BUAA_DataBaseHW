import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname } from 'node:path';
import ts from 'typescript';
import { parse } from 'yaml';

const root = dirname(fileURLToPath(new URL('../package.json', import.meta.url)));
const spec = parse(readFileSync(new URL('../../docs/openapi.yaml', import.meta.url), 'utf8'));
const operations = Object.values(spec.paths).flatMap((methods) => Object.values(methods));
const hits = new Set();
const configFile = ts.readConfigFile(root + '/tsconfig.json', ts.sys.readFile);
const config = ts.parseJsonConfigFileContent(configFile.config, ts.sys, root);
const program = ts.createProgram(config.fileNames, config.options);
const checker = program.getTypeChecker();

for (const file of program.getSourceFiles()) {
  if (!file.fileName.startsWith(root + '/src/') || !file.fileName.endsWith('.tsx')) continue;
  const readers = new Set();
  for (const item of file.statements) {
    if (!ts.isImportDeclaration(item) || !item.moduleSpecifier.text.endsWith('/api/client'))
      continue;
    const names = item.importClause?.namedBindings;
    if (!names || !ts.isNamedImports(names)) continue;
    for (const binding of names.elements) {
      if (['call', 'useData', 'download'].includes((binding.propertyName ?? binding.name).text))
        readers.add(binding.name.text);
    }
  }
  function visit(node) {
    if (
      ts.isCallExpression(node) &&
      ts.isIdentifier(node.expression) &&
      readers.has(node.expression.text)
    ) {
      const arg = node.arguments[0];
      const type = checker.getTypeAtLocation(arg);
      const values = type.isUnion() ? type.types : [type];
      if (!values.every((v) => v.isStringLiteral()) || values.length >= operations.length)
        throw new Error('无法定位界面请求 ' + file.fileName + ': ' + arg.getText());
      for (const v of values) hits.add(v.value);
    }
    ts.forEachChild(node, visit);
  }
  visit(file);
}
for (const { name } of spec.tags) {
  const group = operations.filter((op) => op.tags.includes(name));
  console.log(
    name.padEnd(23),
    group.filter((op) => hits.has(op.operationId)).length + '/' + group.length,
  );
}
const missing = operations.filter((op) => !hits.has(op.operationId)).map((op) => op.operationId);
const unknown = [...hits].filter((id) => !operations.some((op) => op.operationId === id));
if (missing.length || unknown.length) {
  throw new Error('缺失界面调用 ' + missing.join(', ') + '；契约缺失 ' + unknown.join(', '));
}
console.log('界面调用覆盖 ' + hits.size + '/' + operations.length);
