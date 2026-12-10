import { delay, http as mswHttp, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http, setRequestLanguage, setSessionExpiredHandler } from '@/api/http';
import { ApiError, ErrorCode } from '@/api/types/common';
import { API_URL, server } from '@/test/server';

const ok = (data: unknown) => HttpResponse.json({ success: true, data, message: null });
const fail = (status: number, errorCode: string) =>
  HttpResponse.json({ success: false, error_code: errorCode, message: 'backend text' }, { status });

/**
 * A fake backend session: protected routes answer 401 JWT_TOKEN_EXPIRED until /auth/refresh
 * succeeds. Counts the refresh and logout calls.
 */
function fakeSession({ refreshSucceeds = true } = {}) {
  const state = { tokenValid: false, refreshCalls: 0, logoutCalls: 0 };
  server.use(
    mswHttp.get(`${API_URL}/workspaces/:id`, ({ params }) =>
      state.tokenValid ? ok({ id: Number(params.id) }) : fail(401, ErrorCode.JWT_TOKEN_EXPIRED)
    ),
    mswHttp.post(`${API_URL}/auth/refresh`, async () => {
      state.refreshCalls += 1;
      await delay(20);
      if (!refreshSucceeds) {
        return fail(401, ErrorCode.INVALID_REFRESH_TOKEN);
      }
      state.tokenValid = true;
      return ok(null);
    }),
    mswHttp.post(`${API_URL}/auth/logout`, () => {
      state.logoutCalls += 1;
      return ok(null);
    })
  );
  return state;
}

async function rejection(promise: Promise<unknown>): Promise<unknown> {
  return promise.then(
    () => {
      throw new Error('expected the request to fail');
    },
    (error: unknown) => error
  );
}

describe('http client', () => {
  const onSessionExpired = vi.fn();

  beforeEach(() => {
    setSessionExpiredHandler(onSessionExpired);
  });

  afterEach(() => {
    setSessionExpiredHandler(null);
    onSessionExpired.mockReset();
  });

  describe('responses', () => {
    it('unwraps the { success, data } envelope', async () => {
      server.use(mswHttp.get(`${API_URL}/ping`, () => ok({ pong: true })));

      const response = await http.get<{ pong: boolean }>('/ping');

      expect(response.data).toEqual({ pong: true });
    });

    it('keeps the pagination meta next to the items', async () => {
      const meta = {
        current_page: 2,
        per_page: 20,
        total_items: 21,
        total_pages: 2,
        has_next: false,
        has_prev: true,
      };
      server.use(
        mswHttp.get(`${API_URL}/jobs`, () =>
          HttpResponse.json({ success: true, data: [{ id: 1 }], message: null, meta })
        )
      );

      const response = await http.get('/jobs');

      expect(response.data).toEqual({ items: [{ id: 1 }], meta });
    });

    it('turns an error envelope into an ApiError with its code', async () => {
      server.use(mswHttp.get(`${API_URL}/missing`, () => fail(404, ErrorCode.RESOURCE_NOT_FOUND)));

      const error = await rejection(http.get('/missing'));

      expect(error).toBeInstanceOf(ApiError);
      expect(error).toMatchObject({ code: ErrorCode.RESOURCE_NOT_FOUND, status: 404 });
    });

    it('maps an unknown backend code to UNKNOWN_ERROR', async () => {
      server.use(mswHttp.get(`${API_URL}/odd`, () => fail(400, 'SOMETHING_NEW')));

      const error = await rejection(http.get('/odd'));

      expect(error).toMatchObject({ code: ErrorCode.UNKNOWN_ERROR, status: 400 });
    });

    it('collects field errors from a FastAPI 422 body', async () => {
      server.use(
        mswHttp.post(`${API_URL}/workspaces`, () =>
          HttpResponse.json(
            {
              detail: [{ loc: ['body', 'workspace_name'], msg: 'Field required', type: 'missing' }],
            },
            { status: 422 }
          )
        )
      );

      const error = await rejection(http.post('/workspaces', {}));

      expect(error).toMatchObject({
        code: ErrorCode.VALIDATION_ERROR_DETAIL,
        status: 422,
        fieldErrors: { workspace_name: 'Field required' },
      });
    });

    it('reports a request that got no response as NETWORK_ERROR', async () => {
      server.use(mswHttp.get(`${API_URL}/down`, () => HttpResponse.error()));

      const error = await rejection(http.get('/down'));

      expect(error).toMatchObject({ code: ErrorCode.NETWORK_ERROR, status: null });
    });
  });

  describe('access token refresh', () => {
    it('refreshes once on an expired access token and replays the request', async () => {
      const session = fakeSession();

      const response = await http.get('/workspaces/7');

      expect(response.data).toEqual({ id: 7 });
      expect(session.refreshCalls).toBe(1);
      expect(onSessionExpired).not.toHaveBeenCalled();
    });

    it('shares one refresh between concurrent requests', async () => {
      const session = fakeSession();

      const responses = await Promise.all([1, 2, 3].map((id) => http.get(`/workspaces/${id}`)));

      expect(responses.map((r) => r.data)).toEqual([{ id: 1 }, { id: 2 }, { id: 3 }]);
      expect(session.refreshCalls).toBe(1);
    });

    it('ends the session once when the refresh fails, for every waiting request', async () => {
      const session = fakeSession({ refreshSucceeds: false });

      const errors = await Promise.all(
        [1, 2, 3].map((id) => rejection(http.get(`/workspaces/${id}`)))
      );

      for (const error of errors) {
        expect(error).toMatchObject({ code: ErrorCode.SESSION_EXPIRED, status: 401 });
      }
      expect(session.refreshCalls).toBe(1);
      expect(onSessionExpired).toHaveBeenCalledTimes(1);
      await vi.waitFor(() => expect(session.logoutCalls).toBe(1));
    });

    it('does not refresh again when the replayed request is still rejected', async () => {
      let refreshCalls = 0;
      server.use(
        mswHttp.get(`${API_URL}/workspaces/:id`, () => fail(401, ErrorCode.JWT_TOKEN_REVOKED)),
        mswHttp.post(`${API_URL}/auth/refresh`, () => {
          refreshCalls += 1;
          return ok(null);
        }),
        mswHttp.post(`${API_URL}/auth/logout`, () => ok(null))
      );

      const error = await rejection(http.get('/workspaces/1'));

      expect(error).toMatchObject({ code: ErrorCode.JWT_TOKEN_REVOKED, status: 401 });
      expect(refreshCalls).toBe(1);
      expect(onSessionExpired).toHaveBeenCalledTimes(1);
    });

    it('never refreshes for a 401 from the login endpoint', async () => {
      let refreshCalls = 0;
      server.use(
        mswHttp.post(`${API_URL}/auth/login`, () => fail(401, ErrorCode.INVALID_CREDENTIALS)),
        mswHttp.post(`${API_URL}/auth/refresh`, () => {
          refreshCalls += 1;
          return ok(null);
        })
      );

      const error = await rejection(http.post('/auth/login', { username: 'a', password: 'b' }));

      expect(error).toMatchObject({ code: ErrorCode.INVALID_CREDENTIALS, status: 401 });
      expect(refreshCalls).toBe(0);
      expect(onSessionExpired).not.toHaveBeenCalled();
    });

    it('does not refresh on 403', async () => {
      let refreshCalls = 0;
      server.use(
        mswHttp.get(`${API_URL}/workspaces/:id`, () => fail(403, ErrorCode.FORBIDDEN)),
        mswHttp.post(`${API_URL}/auth/refresh`, () => {
          refreshCalls += 1;
          return ok(null);
        })
      );

      const error = await rejection(http.get('/workspaces/1'));

      expect(error).toMatchObject({ code: ErrorCode.FORBIDDEN, status: 403 });
      expect(refreshCalls).toBe(0);
    });
  });

  describe('headers', () => {
    afterEach(() => setRequestLanguage('en'));

    it('sends the UI language as Accept-Language', async () => {
      let received: string | null = null;
      server.use(
        mswHttp.get(`${API_URL}/ping`, ({ request }) => {
          received = request.headers.get('accept-language');
          return ok(null);
        })
      );

      setRequestLanguage('vi');
      await http.get('/ping');

      expect(received).toBe('vi');
    });
  });
});
