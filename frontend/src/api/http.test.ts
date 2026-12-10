import { http as mswHttp, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { http } from '@/api/http';
import { ApiError, ErrorCode } from '@/api/types/common';
import { API_URL, server } from '@/test/server';

describe('http client (smoke)', () => {
  it('unwraps the { success, data } envelope', async () => {
    server.use(
      mswHttp.get(`${API_URL}/ping`, () =>
        HttpResponse.json({ success: true, data: { pong: true }, message: 'ok' })
      )
    );

    const response = await http.get<{ pong: boolean }>('/ping');

    expect(response.data).toEqual({ pong: true });
  });

  it('turns an error envelope into an ApiError', async () => {
    server.use(
      mswHttp.get(`${API_URL}/missing`, () =>
        HttpResponse.json(
          { success: false, error_code: ErrorCode.RESOURCE_NOT_FOUND, message: 'Not found' },
          { status: 404 }
        )
      )
    );

    const error: unknown = await http.get('/missing').catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ code: ErrorCode.RESOURCE_NOT_FOUND, status: 404 });
  });
});
