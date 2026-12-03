import { readFile, mkdir, writeFile } from 'node:fs/promises';
import { parse } from 'yaml';
import openapiTS, { astToString } from 'openapi-typescript';
const spec = parse(await readFile(new URL('../../docs/openapi.yaml', import.meta.url), 'utf8'));
const target = new URL('../src/api/generated/', import.meta.url);
await mkdir(target, { recursive: true });
const endpoints = Object.fromEntries(
  Object.entries(spec.paths).flatMap(([path, methods]) =>
    Object.entries(methods).map(([method, operation]) => [
      operation.operationId,
      [method.toUpperCase(), path],
    ]),
  ),
);
await writeFile(
  new URL('endpoints.ts', target),
  'export const endpoints = ' + JSON.stringify(endpoints, null, 2) + ' as const;\n',
);
await writeFile(new URL('schema.ts', target), astToString(await openapiTS(spec)));
console.log(Object.keys(endpoints).length + ' 个 OpenAPI 操作已载入');
const { feature } = await import('topojson-client');
const world = JSON.parse(
  await readFile(
    new URL('../node_modules/world-atlas/countries-50m.json', import.meta.url),
    'utf8',
  ),
);
const shapes = world.objects.countries.geometries.filter((g) =>
  ['156', '392', '158', '410', '408', '496'].includes(String(g.id)),
);
const eastAsia = feature(world, { type: 'GeometryCollection', geometries: shapes });
await writeFile(new URL('east-asia.json', target), JSON.stringify(eastAsia));
