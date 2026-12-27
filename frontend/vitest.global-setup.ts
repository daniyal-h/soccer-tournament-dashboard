import fs from 'node:fs';
import path from 'node:path';

import type {} from 'vitest';
import type { TestProject } from 'vitest/node';

declare module 'vitest' {
  export interface ProvidedContext {
    openapiSnapshot: unknown;
  }
}

const SNAPSHOT = path.join('docs', 'api', 'openapi.json');

/**
 * Find the backend's committed OpenAPI snapshot (docs/api/openapi.json).
 * Search upwards, because Stryker runs the tests from a sandbox copy of frontend/.
 */
function findSnapshot(start: string): string {
  let directory = start;

  for (;;) {
    const candidate = path.join(directory, SNAPSHOT);

    if (fs.existsSync(candidate)) {
      return candidate;
    }

    const parent = path.dirname(directory);

    if (parent === directory) {
      throw new Error(`${SNAPSHOT} not found above ${start}`);
    }

    directory = parent;
  }
}

/** Give the contract test (src/api/contract.test.ts) the backend's OpenAPI snapshot. */
export default function setup(project: TestProject) {
  const snapshot = fs.readFileSync(findSnapshot(import.meta.dirname), 'utf-8');

  project.provide('openapiSnapshot', JSON.parse(snapshot));
}
