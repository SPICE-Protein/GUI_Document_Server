import { getCsrfToken } from './session.js';

export class ApiError extends Error {
	status: number;
	detail: unknown;

	constructor(status: number, detail: unknown, message: string) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
		this.detail = detail;
	}
}

export type Query = Record<string, string | number | boolean | null | undefined>;

export interface RequestOptions extends Omit<RequestInit, 'body'> {
	query?: Query;
	body?: BodyInit | Record<string, unknown> | null;
}

function buildUrl(path: string, query?: Query): string {
	const url = path.startsWith('/api') ? path : `/api${path}`;
	if (!query) return url;
	const params = new URLSearchParams();
	for (const [key, value] of Object.entries(query)) {
		if (value === undefined || value === null || value === '') continue;
		params.set(key, String(value));
	}
	const search = params.toString();
	return search ? `${url}?${search}` : url;
}

export function errorMessage(error: unknown): string {
	if (error instanceof ApiError) {
		const detail = error.detail as { message?: string; detail?: string } | string | null;
		if (typeof detail === 'string') return detail;
		if (detail && typeof detail === 'object') {
			if (typeof detail.message === 'string') return detail.message;
			if (typeof detail.detail === 'string') return detail.detail;
		}
		return error.message;
	}
	if (error instanceof Error) return error.message;
	return String(error);
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
	const method = (options.method ?? 'GET').toUpperCase();
	const headers = new Headers(options.headers);
	let body = options.body;

	if (body && !(body instanceof FormData) && typeof body === 'object' && !(body instanceof Blob)) {
		headers.set('content-type', 'application/json');
		body = JSON.stringify(body);
	}
	if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
		const csrf = getCsrfToken();
		if (csrf) headers.set('x-sgds-csrf', csrf);
	}

	const response = await fetch(buildUrl(path, options.query), {
		...options,
		method,
		headers,
		body: body as BodyInit | null | undefined,
		credentials: 'same-origin'
	});

	if (!response.ok) {
		let detail: unknown = response.statusText;
		const contentType = response.headers.get('content-type') ?? '';
		if (contentType.includes('application/json')) {
			try {
				const payload = (await response.json()) as { detail?: unknown };
				detail = payload.detail ?? payload;
			} catch {
				detail = response.statusText;
			}
		}
		throw new ApiError(response.status, detail, `Request failed (${response.status})`);
	}

	if (response.status === 204) return undefined as T;
	const contentType = response.headers.get('content-type') ?? '';
	if (contentType.includes('application/json')) return (await response.json()) as T;
	return (await response.text()) as T;
}
