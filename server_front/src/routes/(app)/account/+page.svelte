<script lang="ts">
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { formatDate, relativeTime } from '#lib/format.js';
	import type { ApiToken } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import * as Table from '#lib/components/ui/table/index.js';
	import { ChevronDown, Copy, KeyRound, Plus, RotateCw, Save, Trash2 } from '@lucide/svelte';

	let tokens = $state<ApiToken[]>([]);
	let scopes = $state<{ id: string; description: string }[]>([]);
	let loading = $state(true);
	let error = $state('');

	let profileName = $state('');
	let profileEmail = $state('');
	let profileOrcid = $state('');
	let profileBusy = $state(false);
	let profileError = $state('');
	let seededUser = $state<string | null>(null);

	let currentPassword = $state('');
	let newPassword = $state('');
	let confirmPassword = $state('');
	let passwordBusy = $state(false);
	let passwordError = $state('');

	let tokenOpen = $state(false);
	let tokenName = $state('');
	let tokenScopes = $state<string[]>([]);
	let tokenDays = $state<number | null>(null);
	let tokenBusy = $state(false);
	let tokenError = $state('');
	let expandedScopes = $state<Record<string, boolean>>({});

	let secretOpen = $state(false);
	let secret = $state('');
	let secretName = $state('');

	async function load(): Promise<void> {
		loading = true;
		error = '';
		try {
			const [tokenPayload, scopePayload] = await Promise.all([
				api<{ tokens: ApiToken[] }>('/tokens'),
				api<{ scopes: { id: string; description: string }[] }>('/tokens/scopes')
			]);
			tokens = tokenPayload.tokens;
			scopes = scopePayload.scopes;
			tokenScopes = scopePayload.scopes.map((scope) => scope.id);
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		void load();
	});

	$effect(() => {
		const user = auth.user;
		if (!user || seededUser === user.id) return;
		seededUser = user.id;
		profileName = user.display_name ?? '';
		profileEmail = user.username;
		profileOrcid = user.orcid ?? '';
	});

	async function saveProfile(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		profileError = '';
		const name = profileName.trim();
		const email = profileEmail.trim().toLowerCase();
		const orcid = profileOrcid.trim();
		if (!name) {
			profileError = 'Enter a name.';
			return;
		}
		if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
			profileError = 'Enter a valid email address.';
			return;
		}
		profileBusy = true;
		try {
			await auth.updateProfile(name, email, orcid);
			profileName = auth.user?.display_name ?? name;
			profileEmail = auth.user?.username ?? email;
			profileOrcid = auth.user?.orcid ?? '';
			toasts.success('Profile updated.');
		} catch (caught) {
			profileError = errorMessage(caught);
		} finally {
			profileBusy = false;
		}
	}

	async function changePassword(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		passwordError = '';
		if (newPassword !== confirmPassword) {
			passwordError = 'The new passwords do not match.';
			return;
		}
		passwordBusy = true;
		try {
			await api('/auth/password', {
				method: 'POST',
				body: { current_password: currentPassword, new_password: newPassword }
			});
			currentPassword = '';
			newPassword = '';
			confirmPassword = '';
			toasts.success('Password changed. Other sessions were signed out.');
		} catch (caught) {
			passwordError = errorMessage(caught);
		} finally {
			passwordBusy = false;
		}
	}

	function openToken(): void {
		tokenName = '';
		tokenDays = null;
		tokenScopes = scopes.map((scope) => scope.id);
		tokenError = '';
		tokenOpen = true;
	}

	function toggleScope(id: string): void {
		tokenScopes = tokenScopes.includes(id)
			? tokenScopes.filter((scope) => scope !== id)
			: [...tokenScopes, id];
	}

	function toggleScopes(id: string): void {
		expandedScopes[id] = !expandedScopes[id];
	}

	async function createToken(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		tokenBusy = true;
		tokenError = '';
		try {
			const payload = await api<{ token: string; meta: ApiToken }>('/tokens', {
				method: 'POST',
				body: {
					name: tokenName.trim(),
					scopes: tokenScopes,
					expires_in_days: tokenDays || null
				}
			});
			tokenOpen = false;
			secret = payload.token;
			secretName = payload.meta.name;
			secretOpen = true;
			await load();
		} catch (caught) {
			tokenError = errorMessage(caught);
		} finally {
			tokenBusy = false;
		}
	}

	async function rotate(token: ApiToken): Promise<void> {
		if (!confirm(`Rotate “${token.name}”? The old secret stops working immediately.`)) return;
		try {
			const payload = await api<{ token: string; meta: ApiToken }>(`/tokens/${token.id}/rotate`, {
				method: 'POST'
			});
			secret = payload.token;
			secretName = payload.meta.name;
			secretOpen = true;
			await load();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function revoke(token: ApiToken): Promise<void> {
		if (!confirm(`Revoke “${token.name}”? Clients using it lose access immediately.`)) return;
		try {
			await api(`/tokens/${token.id}`, { method: 'DELETE' });
			await load();
			toasts.success('Token revoked.');
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function copySecret(): Promise<void> {
		await navigator.clipboard.writeText(secret);
		toasts.success('Token copied to the clipboard.');
	}
</script>

<div class="flex flex-col gap-5">
	<PageHeader
		title="Account"
		description="Your profile, password and the tokens SPICE GUI uses to reach this server."
	/>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{:else if loading}
		<div class="grid place-items-center border py-20"><Spinner /></div>
	{:else}
		<section class="flex flex-col gap-4 border p-5">
			<div class="flex flex-wrap items-start justify-between gap-3">
				<div>
					<h2 class="text-sm font-semibold tracking-widest text-muted-foreground uppercase">
						Profile
					</h2>
					<p class="mt-1 text-sm text-muted-foreground">
						Your name appears on threads, comments and locked documents. You sign in with the email
						below.
					</p>
				</div>
				<div class="flex flex-wrap items-center gap-2">
					<Badge variant="secondary">
						{auth.user?.role === 'admin' ? 'administrator' : 'user'}
					</Badge>
					{#if auth.user?.created_at}<span class="text-xs text-muted-foreground">
							joined {relativeTime(auth.user.created_at)}
						</span>{/if}
				</div>
			</div>

			<form class="grid gap-4 sm:grid-cols-2" onsubmit={saveProfile}>
				{#if profileError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive sm:col-span-2"
					>
						{profileError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="profile-name">Name</Field.Label>
					<Input
						id="profile-name"
						autocomplete="name"
						required
						maxlength={120}
						bind:value={profileName}
					/>
				</Field.Field>
				<Field.Field>
					<Field.Label for="profile-email">Email</Field.Label>
					<Input
						id="profile-email"
						type="email"
						autocomplete="email"
						required
						maxlength={64}
						bind:value={profileEmail}
					/>
				</Field.Field>
				<Field.Field class="sm:col-span-2">
					<Field.Label for="profile-orcid">ORCID iD</Field.Label>
					<Input
						id="profile-orcid"
						placeholder="0000-0000-0000-0000"
						maxlength={64}
						bind:value={profileOrcid}
					/>
					<p class="text-xs text-muted-foreground">
						Optional. SPICE GUI reads it after connecting and uses the public record for ELN
						signatures and exports. Enter an iD or an orcid.org URL; leave it empty to unlink.
					</p>
				</Field.Field>
				<div class="flex flex-wrap items-center gap-3 sm:col-span-2">
					<Button type="submit" class="w-fit" disabled={profileBusy}>
						{#if profileBusy}<Spinner />{:else}<Save />{/if}
						Save profile
					</Button>
					<span class="text-xs text-muted-foreground">
						Changing the email changes how you sign in. Sessions stay valid.
					</span>
				</div>
			</form>

			<dl class="grid gap-2 border-t pt-4 text-sm sm:grid-cols-2">
				<div class="flex justify-between gap-2">
					<dt class="text-muted-foreground">Last login</dt>
					<dd>{auth.user?.last_login_at ? formatDate(auth.user.last_login_at) : '—'}</dd>
				</div>
				<div class="flex justify-between gap-2">
					<dt class="text-muted-foreground">Server</dt>
					<dd class="truncate">{auth.server?.server_name ?? '—'}</dd>
				</div>
			</dl>
		</section>

		<section class="border p-5">
			<h2 class="text-sm font-semibold tracking-widest text-muted-foreground uppercase">
				Change password
			</h2>
			<form class="mt-4 grid max-w-md gap-4" onsubmit={changePassword}>
				{#if passwordError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{passwordError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="current-password">Current password</Field.Label>
					<Input id="current-password" type="password" required bind:value={currentPassword} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="new-password">New password</Field.Label>
					<Input
						id="new-password"
						type="password"
						required
						minlength={8}
						bind:value={newPassword}
					/>
				</Field.Field>
				<Field.Field>
					<Field.Label for="confirm-password">Confirm new password</Field.Label>
					<Input
						id="confirm-password"
						type="password"
						required
						minlength={8}
						bind:value={confirmPassword}
					/>
				</Field.Field>
				<Button type="submit" class="w-fit" disabled={passwordBusy}>
					{#if passwordBusy}<Spinner />{:else}<KeyRound />{/if}
					Update password
				</Button>
			</form>
		</section>

		<section class="flex flex-col gap-4 border p-5">
			<div class="flex flex-wrap items-center justify-between gap-3">
				<div>
					<h2 class="text-sm font-semibold tracking-widest text-muted-foreground uppercase">
						API tokens
					</h2>
					<p class="mt-1 text-sm text-muted-foreground">
						SPICE GUI stores the token locally and sends it as a Bearer token. Only the token secret
						can read or write file contents.
					</p>
				</div>
				<Button onclick={openToken}><Plus /> New token</Button>
			</div>
			<div class="overflow-x-auto border">
				<Table.Root>
					<Table.Header>
						<Table.Row>
							<Table.Head>Name</Table.Head>
							<Table.Head>Prefix</Table.Head>
							<Table.Head>Scopes</Table.Head>
							<Table.Head>Created</Table.Head>
							<Table.Head>Last used</Table.Head>
							<Table.Head>Status</Table.Head>
							<Table.Head class="text-end">Actions</Table.Head>
						</Table.Row>
					</Table.Header>
					<Table.Body>
						{#each tokens as token (token.id)}
							<Table.Row>
								<Table.Cell class="font-medium">{token.name}</Table.Cell>
								<Table.Cell class="font-mono text-xs text-muted-foreground">
									{token.prefix}…
								</Table.Cell>
								<Table.Cell class="align-top">
									{#if token.scopes.includes('*') || token.scopes.length === 0}
										<span class="text-xs text-muted-foreground">all scopes</span>
									{:else}
										<button
											type="button"
											class="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
											aria-expanded={!!expandedScopes[token.id]}
											onclick={() => toggleScopes(token.id)}
										>
											{token.scopes.length}
											{token.scopes.length === 1 ? 'scope' : 'scopes'}
											<ChevronDown
												class="size-3 transition-transform {expandedScopes[token.id]
													? 'rotate-180'
													: ''}"
											/>
										</button>
										{#if expandedScopes[token.id]}
											<ul class="mt-2 grid gap-0.5 border-l pl-2">
												{#each token.scopes as scope (scope)}
													<li class="font-mono text-[11px] text-muted-foreground">{scope}</li>
												{/each}
											</ul>
										{/if}
									{/if}
								</Table.Cell>
								<Table.Cell class="text-xs text-muted-foreground">
									{formatDate(token.created_at)}
								</Table.Cell>
								<Table.Cell class="text-xs text-muted-foreground">
									{token.last_used_at ? relativeTime(token.last_used_at) : 'Never'}
								</Table.Cell>
								<Table.Cell>
									<Badge variant={token.revoked_at ? 'secondary' : 'default'}>
										{token.revoked_at ? 'revoked' : 'active'}
									</Badge>
								</Table.Cell>
								<Table.Cell class="text-end">
									{#if !token.revoked_at}
										<div class="flex justify-end gap-1">
											<Button variant="ghost" size="sm" onclick={() => void rotate(token)}>
												<RotateCw /> Rotate
											</Button>
											<Button
												variant="ghost"
												size="icon-sm"
												aria-label="Revoke token"
												onclick={() => void revoke(token)}
											>
												<Trash2 />
											</Button>
										</div>
									{/if}
								</Table.Cell>
							</Table.Row>
						{:else}
							<Table.Row>
								<Table.Cell colspan={7} class="py-10 text-center text-sm text-muted-foreground">
									No tokens yet. Create one to connect SPICE GUI.
								</Table.Cell>
							</Table.Row>
						{/each}
					</Table.Body>
				</Table.Root>
			</div>
		</section>
	{/if}
</div>

<Dialog.Root bind:open={tokenOpen}>
	<Dialog.Content class="sm:max-w-lg">
		<form onsubmit={createToken}>
			<Dialog.Header>
				<Dialog.Title>New API token</Dialog.Title>
				<Dialog.Description>
					The secret is shown once after creation. Store it in SPICE GUI, not in this browser.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if tokenError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{tokenError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="token-name">Name</Field.Label>
					<Input
						id="token-name"
						required
						maxlength={120}
						placeholder="Lab desktop"
						bind:value={tokenName}
					/>
				</Field.Field>
				<Field.Field>
					<Field.Label for="token-days">Expires after</Field.Label>
					<Input
						id="token-days"
						type="number"
						min={1}
						max={3650}
						placeholder="Never"
						bind:value={tokenDays}
					/>
					<p class="text-xs text-muted-foreground">
						Leave blank for no expiry. Rotation is still recommended.
					</p>
				</Field.Field>
				<div class="grid gap-2">
					<p class="text-sm font-medium">Scopes</p>
					{#each scopes as scope (scope.id)}
						<label class="flex items-center gap-2 text-sm">
							<input
								type="checkbox"
								checked={tokenScopes.includes(scope.id)}
								onchange={() => toggleScope(scope.id)}
							/>
							<span class="font-mono text-xs">{scope.id}</span>
						</label>
					{/each}
					{#if tokenScopes.length === 0}
						<p class="text-xs text-amber-600 dark:text-amber-400">
							No scopes selected means every scope is granted.
						</p>
					{/if}
				</div>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (tokenOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={tokenBusy || !tokenName.trim()}>Create token</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root bind:open={secretOpen}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Token secret</Dialog.Title>
			<Dialog.Description>{secretName} · copy it now; it cannot be shown again.</Dialog.Description>
		</Dialog.Header>
		<div class="py-4">
			<code class="block border bg-muted/50 p-3 font-mono text-xs break-all">{secret}</code>
		</div>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => (secretOpen = false)}>Close</Button>
			<Button onclick={() => void copySecret()}><Copy /> Copy token</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
