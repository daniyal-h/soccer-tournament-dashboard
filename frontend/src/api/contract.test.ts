/**
 * Contract test: the frontend's API functions and type guards against the backend's
 * committed OpenAPI snapshot (docs/api/openapi.json, provided by vitest.global-setup.ts).
 *
 * For every frontend-facing GET route, sample payloads are built from the route's
 * 200 response schema and returned from a mocked fetch. Each API function must accept
 * them. Samples contain every declared field, because the backend serializes all of
 * them, and together they use every enum value and both sides of every nullable field.
 *
 * A renamed or removed response field, a new enum value or a new route without a
 * frontend guard fails here once the snapshot is regenerated
 * (`python -m app.openapi_snapshot`, from backend/).
 */
import { afterEach, describe, expect, inject, it, vi } from 'vitest';

import { LEADERBOARD_CATEGORIES } from '@/constants/playerLeaderboards';

import { getBracket } from './bracketsApi';
import { ApiError, apiGet } from './client';
import { getMatch, getMatches } from './matchesApi';
import { getMatchEvents } from './matchEventsApi';
import { getPlayerLeaderboard } from './playerLeaderboardsApi';
import { getStandings } from './standingsApi';
import { getTeamMatches, getTeamProfile, getTeamSquad } from './teamsApi';
import { getTournaments } from './tournamentsApi';
import { getTournamentTeams } from './tournamentTeamsApi';

declare module 'vitest' {
  export interface ProvidedContext {
    openapiSnapshot: OpenApiDocument;
  }
}

type Schema = {
  $ref?: string;
  anyOf?: Schema[];
  oneOf?: Schema[];
  allOf?: Schema[];
  enum?: unknown[];
  const?: unknown;
  type?: string | string[];
  format?: string;
  properties?: Record<string, Schema>;
  additionalProperties?: boolean | Schema;
  items?: Schema;
};

type Operation = {
  parameters?: { name: string; in: string; schema: Schema }[];
  responses: Record<string, { content?: Record<string, { schema: Schema }> }>;
};

type OpenApiDocument = {
  paths: Record<string, Record<string, Operation>>;
  components: { schemas: Record<string, Schema> };
};

const API_PREFIX = '/api/v1';

// route prefixes the frontend reads; admin, health and the root route are not frontend contracts
const FRONTEND_PREFIXES = [`${API_PREFIX}/tournaments`, `${API_PREFIX}/matches`];

const ROUTES: Record<string, { url: string; call: () => Promise<unknown> }> = {
  '/api/v1/tournaments': {
    url: '/tournaments',
    call: () => getTournaments(),
  },
  '/api/v1/tournaments/{tournament_id}/standings': {
    url: '/tournaments/1/standings',
    call: () => getStandings({ tournamentId: 1 }),
  },
  '/api/v1/tournaments/{tournament_id}/matches': {
    url: '/tournaments/1/matches',
    call: () => getMatches({ tournament_id: 1 }),
  },
  '/api/v1/tournaments/{tournament_id}/teams': {
    url: '/tournaments/1/teams',
    call: () => getTournamentTeams({ tournament_id: 1 }),
  },
  '/api/v1/tournaments/{tournament_id}/teams/{team_id}/profile': {
    url: '/tournaments/1/teams/2/profile',
    call: () => getTeamProfile({ tournament_id: 1, team_id: 2 }),
  },
  '/api/v1/tournaments/{tournament_id}/teams/{team_id}/matches': {
    url: '/tournaments/1/teams/2/matches',
    call: () => getTeamMatches({ tournament_id: 1, team_id: 2 }),
  },
  '/api/v1/tournaments/{tournament_id}/teams/{team_id}/squad': {
    url: '/tournaments/1/teams/2/squad',
    call: () => getTeamSquad({ tournament_id: 1, team_id: 2 }),
  },
  '/api/v1/tournaments/{tournament_id}/player-leaderboards': {
    url: '/tournaments/1/player-leaderboards?category=goals',
    call: () => getPlayerLeaderboard({ tournament_id: 1, category: 'goals' }),
  },
  '/api/v1/tournaments/{tournament_id}/bracket': {
    url: '/tournaments/1/bracket',
    call: () => getBracket({ tournament_id: 1 }),
  },
  '/api/v1/matches/{match_id}': {
    url: '/matches/3',
    call: () => getMatch({ match_id: 3 }),
  },
  '/api/v1/matches/{match_id}/events': {
    url: '/matches/3/events',
    call: () => getMatchEvents({ match_id: 3 }),
  },
};

const openapi = inject('openapiSnapshot');

function resolve(schema: Schema): Schema {
  if (!schema.$ref) {
    return schema;
  }

  const name = schema.$ref.replace('#/components/schemas/', '');
  const resolved = openapi.components.schemas[name];

  if (!resolved) {
    throw new Error(`Unresolved schema reference ${schema.$ref}`);
  }

  return resolve(resolved);
}

/** The alternatives at a choice point (a union, a nullable field or an enum), if any. */
function choices(schema: Schema): unknown[] | undefined {
  if (schema.anyOf ?? schema.oneOf) {
    return schema.anyOf ?? schema.oneOf;
  }

  if (schema.enum) {
    return schema.enum;
  }

  if (Array.isArray(schema.type)) {
    return schema.type.map((type) => ({ ...schema, type }));
  }

  return undefined;
}

function maxChoices(): number {
  let max = 1;

  const visit = (value: unknown) => {
    if (typeof value !== 'object' || value === null) {
      return;
    }

    const options = choices(value as Schema);

    if (options) {
      max = Math.max(max, options.length);
    }

    Object.values(value).forEach(visit);
  };

  visit(openapi);

  return max;
}

function sampleString(format: string | undefined): string {
  if (format === 'date-time') {
    return '2026-07-19T19:00:00Z';
  }

  if (format === 'date') {
    return '2026-07-19';
  }

  return 'text';
}

/**
 * Build a value that matches the schema. At every choice point, the sample takes
 * option `variant` modulo the number of options, so the variants cover each option.
 */
function sample(input: Schema, variant: number): unknown {
  const schema = resolve(input);

  if ('const' in schema) {
    return schema.const;
  }

  if (schema.allOf) {
    return Object.assign({}, ...schema.allOf.map((part) => sample(part, variant)));
  }

  const options = choices(schema);

  if (options) {
    const option = options[variant % options.length];

    return schema.enum ? option : sample(option as Schema, variant);
  }

  switch (schema.type) {
    case 'object': {
      if (schema.properties) {
        return Object.fromEntries(
          Object.entries(schema.properties).map(([name, property]) => [
            name,
            sample(property, variant),
          ]),
        );
      }

      if (typeof schema.additionalProperties === 'object') {
        return { A: sample(schema.additionalProperties, variant) };
      }

      return {};
    }
    case 'array':
      // one item, so a guard's every() check sees a real element
      return schema.items ? [sample(schema.items, variant)] : [];
    case 'string':
      return sampleString(schema.format);
    case 'integer':
      return 1;
    case 'number':
      return 1.5;
    case 'boolean':
      return true;
    case 'null':
      return null;
    default:
      throw new Error(`Unsupported schema: ${JSON.stringify(schema)}`);
  }
}

function responseSchema(path: string): Schema {
  const schema = openapi.paths[path]?.get?.responses['200']?.content?.['application/json']?.schema;

  if (!schema) {
    throw new Error(`No 200 JSON response schema for GET ${path}`);
  }

  return schema;
}

const frontendPaths = Object.keys(openapi.paths)
  .filter((path) => openapi.paths[path].get)
  .filter((path) => FRONTEND_PREFIXES.some((prefix) => path.startsWith(prefix)))
  .sort();

const variants = Array.from({ length: maxChoices() }, (_, index) => index);

const mockFetch = vi.fn();

vi.stubGlobal('fetch', mockFetch);

describe('API contract with the backend OpenAPI snapshot', () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it('has a frontend API function for every frontend-facing GET route', () => {
    expect(Object.keys(ROUTES).sort()).toEqual(frontendPaths);
  });

  describe.each(Object.entries(ROUTES))('GET %s', (path, route) => {
    it('is requested at the documented path', async () => {
      mockFetch.mockResolvedValueOnce({
        ok: true,
        json: async () => sample(responseSchema(path), 0),
      });

      await route.call();

      const requested = new URL(mockFetch.mock.calls[0][0] as string);
      const backendPath = path.replace(/\{\w+\}/g, '[^/]+');

      expect(requested.pathname).toMatch(new RegExp(`^${backendPath}$`));
      expect(`${requested.pathname.slice(API_PREFIX.length)}${requested.search}`).toBe(route.url);
    });

    it.each(variants)('accepts sample response %i', async (variant) => {
      const body = sample(responseSchema(path), variant);

      mockFetch.mockResolvedValueOnce({ ok: true, json: async () => body });

      await expect(route.call()).resolves.toBeDefined();
    });
  });

  it('only requests leaderboard categories the backend accepts', () => {
    const parameter = openapi.paths[
      '/api/v1/tournaments/{tournament_id}/player-leaderboards'
    ].get.parameters?.find((p) => p.name === 'category');
    const accepted = resolve(parameter?.schema ?? {}).enum;

    expect(accepted).toBeDefined();
    expect(accepted).toEqual(expect.arrayContaining([...LEADERBOARD_CATEGORIES]));
  });

  it('builds a sample that is missing a removed field, which a guard rejects', async () => {
    // guards the method above: a sample without a required field must fail its guard
    const body = sample(responseSchema('/api/v1/tournaments'), 0) as Record<string, unknown>[];
    delete body[0].name;

    mockFetch.mockResolvedValueOnce({ ok: true, json: async () => body });

    await expect(getTournaments()).rejects.toThrow('Invalid tournaments response');
  });
});

describe('error envelope contract', () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  // the bodies built by error_response in backend/app/schemas/errors.py
  it.each([
    [422, 'VALIDATION_ERROR', 'Invalid request: query.group'],
    [429, 'RATE_LIMITED', 'Rate limit exceeded. Please try again later.'],
    [503, 'SERVICE_UNAVAILABLE', 'Database temporarily unavailable'],
    [500, 'INTERNAL_ERROR', 'Internal server error'],
  ])('reads status and code from a %i envelope', async (status, code, message) => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status,
      json: async () => ({ error: { status, code, message } }),
    });

    const error = await apiGet('/tournaments').catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(status);
    expect((error as ApiError).code).toBe(code);
  });
});
