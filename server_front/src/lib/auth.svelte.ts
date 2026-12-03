import { api } from './api/client.js';
import { setCsrfToken } from './api/session.js';
import type { ServerInfo, SessionPayload, User } from './api/types.js';

class AuthStore {
	user = $state<User | null>(null);
	server = $state<ServerInfo | null>(null);
	ready = $state(false);

	get isAdmin(): boolean {
		return this.user?.role === 'admin';
	}

	async bootstrap(): Promise<void> {
		try {
			this.server = await api<ServerInfo>('/server');
		} catch {
			this.server = null;
		}
		try {
			const me = await api<{ user: User; csrf: string | null }>('/auth/me');
			this.user = me.user;
			setCsrfToken(me.csrf);
		} catch {
			this.user = null;
			setCsrfToken(null);
		}
		this.ready = true;
	}

	applySession(payload: SessionPayload): void {
		this.user = payload.user;
		setCsrfToken(payload.csrf);
	}

	async login(username: string, password: string): Promise<void> {
		const payload = await api<SessionPayload>('/auth/login', {
			method: 'POST',
			body: { username, password }
		});
		this.applySession(payload);
	}

	async setup(
		username: string,
		password: string,
		displayName: string,
		labName: string
	): Promise<void> {
		const payload = await api<SessionPayload>('/auth/setup', {
			method: 'POST',
			body: { username, password, display_name: displayName, lab_name: labName || null }
		});
		this.applySession(payload);
		await this.refreshServer();
	}

	async register(input: {
		username: string;
		password: string;
		displayName: string;
		inviteCode: string;
	}): Promise<void> {
		const payload = await api<SessionPayload>('/auth/register', {
			method: 'POST',
			body: {
				username: input.username,
				password: input.password,
				display_name: input.displayName,
				invite_code: input.inviteCode || null
			}
		});
		this.applySession(payload);
	}

	async updateProfile(displayName: string, email: string, orcid = ''): Promise<void> {
		const payload = await api<{ user: User }>('/auth/me', {
			method: 'PATCH',
			body: { display_name: displayName, email, orcid }
		});
		this.user = payload.user;
	}

	async logout(): Promise<void> {
		try {
			await api('/auth/logout', { method: 'POST' });
		} finally {
			this.user = null;
			setCsrfToken(null);
		}
	}

	async refreshServer(): Promise<void> {
		this.server = await api<ServerInfo>('/server');
	}
}

export const auth = new AuthStore();
