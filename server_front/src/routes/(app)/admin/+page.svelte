<script lang="ts">
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { formatDate, formatSize, relativeTime } from '#lib/format.js';
	import type { AuditEvent, Invite, Library, ServerSettings, Stats, User } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import * as Table from '#lib/components/ui/table/index.js';
	import * as Tabs from '#lib/components/ui/tabs/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import {
		Copy,
		Database,
		HardDrive,
		KeyRound,
		Plus,
		RefreshCw,
		Trash2,
		UserPlus
	} from '@lucide/svelte';

	let tab = $state('overview');
	let loading = $state(true);
	let error = $state('');

	let settings = $state<ServerSettings | null>(null);
	let settingsForm = $state({
		lab_name: '',
		server_name: '',
		description: '',
		accent_color: '#2563eb',
		registration_mode: 'invite'
	});
	let settingsBusy = $state(false);
	let settingsError = $state('');

	let stats = $state<Stats | null>(null);
	let invites = $state<Invite[]>([]);
	let users = $state<User[]>([]);
	let libraries = $state<Library[]>([]);
	let audit = $state<AuditEvent[]>([]);
	let auditTotal = $state(0);
	let auditQuery = $state('');

	let inviteOpen = $state(false);
	let inviteNote = $state('');
	let inviteRole = $state<'user' | 'admin'>('user');
	let inviteLibrary = $state('');
	let inviteLibraryRole = $state<'owner' | 'editor' | 'viewer'>('editor');
	let inviteUses = $state(1);
	let inviteExpiry = $state('');
	let inviteBusy = $state(false);
	let inviteError = $state('');

	let userOpen = $state(false);
	let newUsername = $state('');
	let newDisplayName = $state('');
	let newPassword = $state('');
	let newRole = $state<'user' | 'admin'>('user');
	let userBusy = $state(false);
	let userError = $state('');

	let resetOpen = $state(false);
	let resetTarget = $state<User | null>(null);
	let resetPassword = $state('');
	let resetBusy = $state(false);

	let gcBusy = $state(false);

	async function loadAll(): Promise<void> {
		if (!auth.isAdmin) {
			loading = false;
			return;
		}
		loading = true;
		error = '';
		try {
			const [
				settingsPayload,
				statsPayload,
				invitePayload,
				userPayload,
				libraryPayload,
				auditPayload
			] = await Promise.all([
				api<{ settings: ServerSettings }>('/admin/settings'),
				api<Stats>('/admin/stats'),
				api<{ invites: Invite[] }>('/admin/invites'),
				api<{ users: User[] }>('/users'),
				api<{ libraries: Library[] }>('/libraries'),
				api<{ events: AuditEvent[]; total: number }>('/admin/audit', {
					query: { limit: 100 }
				})
			]);
			settings = settingsPayload.settings;
			settingsForm = {
				lab_name: settings.lab_name,
				server_name: settings.server_name,
				description: settings.description,
				accent_color: settings.accent_color,
				registration_mode: settings.registration_mode
			};
			stats = statsPayload;
			invites = invitePayload.invites;
			users = userPayload.users;
			libraries = libraryPayload.libraries;
			audit = auditPayload.events;
			auditTotal = auditPayload.total;
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		if (auth.ready && auth.isAdmin) void loadAll();
		else if (auth.ready) loading = false;
	});

	async function saveSettings(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		settingsBusy = true;
		settingsError = '';
		try {
			const payload = await api<{ settings: ServerSettings }>('/admin/settings', {
				method: 'PATCH',
				body: settingsForm
			});
			settings = payload.settings;
			await auth.refreshServer();
			toasts.success('Server identity saved.');
		} catch (caught) {
			settingsError = errorMessage(caught);
		} finally {
			settingsBusy = false;
		}
	}

	async function createInvite(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		inviteBusy = true;
		inviteError = '';
		try {
			await api('/admin/invites', {
				method: 'POST',
				body: {
					note: inviteNote.trim(),
					role: inviteRole,
					library_id: inviteLibrary || null,
					library_role: inviteLibraryRole,
					max_uses: inviteUses,
					expires_at: inviteExpiry ? new Date(`${inviteExpiry}T23:59:59`).toISOString() : null
				}
			});
			inviteOpen = false;
			inviteNote = '';
			inviteUses = 1;
			inviteExpiry = '';
			await loadAll();
			toasts.success('Invite created.');
		} catch (caught) {
			inviteError = errorMessage(caught);
		} finally {
			inviteBusy = false;
		}
	}

	async function copyCode(code: string): Promise<void> {
		await navigator.clipboard.writeText(code);
		toasts.success(`Copied ${code}`);
	}

	async function revokeInvite(invite: Invite): Promise<void> {
		if (!confirm(`Revoke ${invite.code}? Existing accounts keep working.`)) return;
		try {
			await api(`/admin/invites/${invite.id}`, { method: 'DELETE' });
			await loadAll();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function purgeInvite(invite: Invite): Promise<void> {
		if (!confirm(`Delete unused invite ${invite.code}?`)) return;
		try {
			await api(`/admin/invites/${invite.id}/purge`, { method: 'DELETE' });
			await loadAll();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function createUser(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		userBusy = true;
		userError = '';
		try {
			await api('/users', {
				method: 'POST',
				body: {
					username: newUsername.trim(),
					display_name: newDisplayName.trim(),
					password: newPassword,
					role: newRole
				}
			});
			userOpen = false;
			newUsername = '';
			newDisplayName = '';
			newPassword = '';
			newRole = 'user';
			await loadAll();
			toasts.success('Account created.');
		} catch (caught) {
			userError = errorMessage(caught);
		} finally {
			userBusy = false;
		}
	}

	async function updateUser(
		user: User,
		patch: { role?: 'user' | 'admin'; disabled?: boolean }
	): Promise<void> {
		try {
			const payload = await api<{ user: User }>(`/users/${user.id}`, {
				method: 'PATCH',
				body: patch
			});
			users = users.map((item) => (item.id === user.id ? payload.user : item));
		} catch (caught) {
			toasts.error(errorMessage(caught));
			await loadAll();
		}
	}

	function openReset(user: User): void {
		resetTarget = user;
		resetPassword = '';
		resetOpen = true;
	}

	async function submitReset(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!resetTarget) return;
		resetBusy = true;
		try {
			await api(`/users/${resetTarget.id}/password`, {
				method: 'POST',
				body: { new_password: resetPassword }
			});
			resetOpen = false;
			toasts.success('Password reset. Existing sessions were signed out.');
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			resetBusy = false;
		}
	}

	async function deleteUser(user: User): Promise<void> {
		if (!confirm(`Delete ${user.username}? Accounts that own content must be disabled instead.`))
			return;
		try {
			await api(`/users/${user.id}`, { method: 'DELETE' });
			await loadAll();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function runGc(): Promise<void> {
		if (!confirm('Delete unreferenced blobs older than 60 minutes? This cannot be undone.')) return;
		gcBusy = true;
		try {
			const result = await api<{ removed: number; bytes: number; referenced: number }>(
				'/admin/storage/gc',
				{
					method: 'POST',
					query: { min_age_seconds: 3600 }
				}
			);
			toasts.success(
				`Removed ${result.removed} blobs (${formatSize(result.bytes)}). ${result.referenced} still referenced.`
			);
			await loadAll();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			gcBusy = false;
		}
	}

	const filteredAudit = $derived(
		auditQuery.trim()
			? audit.filter((event) => {
					const needle = auditQuery.trim().toLowerCase();
					return (
						event.action.toLowerCase().includes(needle) ||
						event.resource_type.toLowerCase().includes(needle) ||
						(event.user?.display_name ?? '').toLowerCase().includes(needle)
					);
				})
			: audit
	);
</script>

<div class="flex flex-col gap-5">
	<PageHeader
		title="Server settings"
		description="Identity, registration policy and the people who use this server."
	/>

	{#if !auth.isAdmin}
		<div class="border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm">
			Administrator access is required. Ask an administrator to change your role.
		</div>
	{:else if loading}
		<div class="grid place-items-center border py-24"><Spinner /></div>
	{:else if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{:else}
		<Tabs.Root bind:value={tab}>
			<Tabs.List>
				<Tabs.Trigger value="overview">Overview</Tabs.Trigger>
				<Tabs.Trigger value="settings">Identity</Tabs.Trigger>
				<Tabs.Trigger value="invites">Invites</Tabs.Trigger>
				<Tabs.Trigger value="users">People</Tabs.Trigger>
				<Tabs.Trigger value="audit">Audit</Tabs.Trigger>
			</Tabs.List>

			<Tabs.Content value="overview" class="flex flex-col gap-5 pt-4">
				{#if stats}
					<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
						<div class="border p-4">
							<p class="text-xs tracking-widest text-muted-foreground uppercase">Accounts</p>
							<p class="mt-2 text-3xl font-semibold tabular-nums">{stats.users.active}</p>
							<p class="text-xs text-muted-foreground">
								{stats.users.admins} admins · {stats.users.total} total
							</p>
						</div>
						<div class="border p-4">
							<p class="text-xs tracking-widest text-muted-foreground uppercase">Libraries</p>
							<p class="mt-2 text-3xl font-semibold tabular-nums">{stats.libraries}</p>
							<p class="text-xs text-muted-foreground">{stats.folders} folders</p>
						</div>
						<div class="border p-4">
							<p class="text-xs tracking-widest text-muted-foreground uppercase">Files</p>
							<p class="mt-2 text-3xl font-semibold tabular-nums">{stats.documents}</p>
							<p class="text-xs text-muted-foreground">{formatSize(stats.bytes)} stored</p>
						</div>
						<div class="border p-4">
							<p class="text-xs tracking-widest text-muted-foreground uppercase">Collaboration</p>
							<p class="mt-2 text-3xl font-semibold tabular-nums">{stats.threads + stats.tasks}</p>
							<p class="text-xs text-muted-foreground">
								{stats.threads} threads · {stats.tasks} tasks
							</p>
						</div>
					</div>
					<div class="grid gap-4 lg:grid-cols-2">
						<div class="border p-4">
							<h2 class="flex items-center gap-2 text-sm font-semibold">
								<Database class="size-4" /> Library activity
							</h2>
							<dl class="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-sm">
								<dt class="text-muted-foreground">Threads / posts</dt>
								<dd class="text-end tabular-nums">{stats.threads} / {stats.posts}</dd>
								<dt class="text-muted-foreground">Boards / tasks</dt>
								<dd class="text-end tabular-nums">{stats.boards} / {stats.tasks}</dd>
								<dt class="text-muted-foreground">Task comments</dt>
								<dd class="text-end tabular-nums">{stats.comments}</dd>
								<dt class="text-muted-foreground">Active edit leases</dt>
								<dd class="text-end tabular-nums">{stats.locks}</dd>
								<dt class="text-muted-foreground">API tokens</dt>
								<dd class="text-end tabular-nums">{stats.tokens}</dd>
								<dt class="text-muted-foreground">Usable invites</dt>
								<dd class="text-end tabular-nums">
									{stats.invites.active} of {stats.invites.total}
								</dd>
							</dl>
						</div>
						<div class="border p-4">
							<h2 class="flex items-center gap-2 text-sm font-semibold">
								<HardDrive class="size-4" /> Storage maintenance
							</h2>
							<p class="mt-2 text-sm text-muted-foreground">
								Blob storage is content-addressed and shared across versions. Garbage collection
								removes blobs no version or document references and whose file is at least 60
								minutes old.
							</p>
							<Button class="mt-3" variant="outline" onclick={runGc} disabled={gcBusy}>
								{#if gcBusy}<Spinner />{:else}<RefreshCw />{/if}
								Run garbage collection
							</Button>
						</div>
					</div>
					{#if stats.kinds.length > 0}
						<div class="border p-4">
							<h2 class="text-sm font-semibold">Files by kind</h2>
							<div class="mt-2 flex flex-wrap gap-2">
								{#each stats.kinds as kind (kind.kind)}
									<Badge variant="secondary">{kind.kind} · {kind.count}</Badge>
								{/each}
							</div>
						</div>
					{/if}
				{/if}
			</Tabs.Content>

			<Tabs.Content value="settings" class="pt-4">
				<form class="grid max-w-2xl gap-5 border p-5" onsubmit={saveSettings}>
					<div>
						<h2 class="font-semibold">Server identity</h2>
						<p class="mt-1 text-sm text-muted-foreground">
							Shown on the sign-in screen, sidebar and public server endpoint.
						</p>
					</div>
					{#if settingsError}
						<div
							class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
						>
							{settingsError}
						</div>
					{/if}
					<Field.Field>
						<Field.Label for="lab-name">Lab name</Field.Label>
						<Input id="lab-name" required maxlength={160} bind:value={settingsForm.lab_name} />
					</Field.Field>
					<Field.Field>
						<Field.Label for="server-name">Server name</Field.Label>
						<Input
							id="server-name"
							required
							maxlength={160}
							bind:value={settingsForm.server_name}
						/>
					</Field.Field>
					<Field.Field>
						<Field.Label for="server-description">Description</Field.Label>
						<Textarea
							id="server-description"
							rows={3}
							maxlength={4000}
							bind:value={settingsForm.description}
						/>
					</Field.Field>
					<div class="grid gap-4 sm:grid-cols-2">
						<Field.Field>
							<Field.Label for="accent">Accent colour</Field.Label>
							<div class="flex gap-2">
								<input
									id="accent"
									type="color"
									class="h-10 w-14 border"
									bind:value={settingsForm.accent_color}
								/>
								<Input
									class="flex-1"
									bind:value={settingsForm.accent_color}
									pattern={'^#[0-9a-fA-F]{6}$'}
								/>
							</div>
						</Field.Field>
						<Field.Field>
							<Field.Label for="registration">Registration</Field.Label>
							<select
								id="registration"
								class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
								bind:value={settingsForm.registration_mode}
							>
								<option value="invite">Invite code required</option>
								<option value="open">Open registration</option>
								<option value="closed">Closed</option>
							</select>
						</Field.Field>
					</div>
					<Button type="submit" class="w-fit" disabled={settingsBusy}>
						{#if settingsBusy}<Spinner />{/if}
						Save identity
					</Button>
				</form>
			</Tabs.Content>

			<Tabs.Content value="invites" class="flex flex-col gap-4 pt-4">
				<div class="flex items-center justify-between">
					<p class="text-sm text-muted-foreground">
						Invite codes register an account and optionally join a library in one step.
					</p>
					<Button onclick={() => (inviteOpen = true)}><Plus /> New invite</Button>
				</div>
				<div class="overflow-x-auto border">
					<Table.Root>
						<Table.Header>
							<Table.Row>
								<Table.Head>Code</Table.Head>
								<Table.Head>Note</Table.Head>
								<Table.Head>Grants</Table.Head>
								<Table.Head>Uses</Table.Head>
								<Table.Head>Status</Table.Head>
								<Table.Head>Expires</Table.Head>
								<Table.Head class="text-end">Actions</Table.Head>
							</Table.Row>
						</Table.Header>
						<Table.Body>
							{#each invites as invite (invite.id)}
								<Table.Row>
									<Table.Cell class="font-mono text-xs">{invite.code}</Table.Cell>
									<Table.Cell class="max-w-48 truncate text-muted-foreground">
										{invite.note || '—'}
									</Table.Cell>
									<Table.Cell class="text-xs">
										{invite.role}
										{#if invite.library_id}<span class="text-muted-foreground">
												· {invite.library_name} ({invite.library_role})
											</span>{/if}
									</Table.Cell>
									<Table.Cell class="tabular-nums">{invite.uses} / {invite.max_uses}</Table.Cell>
									<Table.Cell>
										<Badge variant={invite.status === 'active' ? 'default' : 'secondary'}>
											{invite.status}
										</Badge>
									</Table.Cell>
									<Table.Cell class="text-xs text-muted-foreground">
										{invite.expires_at ? formatDate(invite.expires_at) : 'Never'}
									</Table.Cell>
									<Table.Cell class="text-end">
										<div class="flex justify-end gap-1">
											<Button
												variant="ghost"
												size="icon-sm"
												aria-label="Copy invite code"
												onclick={() => void copyCode(invite.code)}
											>
												<Copy />
											</Button>
											{#if invite.status === 'active' || invite.status === 'exhausted'}
												<Button variant="ghost" size="sm" onclick={() => void revokeInvite(invite)}>
													Revoke
												</Button>
											{/if}
											{#if invite.uses === 0}
												<Button
													variant="ghost"
													size="icon-sm"
													aria-label="Delete invite"
													onclick={() => void purgeInvite(invite)}
												>
													<Trash2 />
												</Button>
											{/if}
										</div>
									</Table.Cell>
								</Table.Row>
							{:else}
								<Table.Row>
									<Table.Cell colspan={7} class="py-10 text-center text-sm text-muted-foreground">
										No invites yet.
									</Table.Cell>
								</Table.Row>
							{/each}
						</Table.Body>
					</Table.Root>
				</div>
			</Tabs.Content>

			<Tabs.Content value="users" class="flex flex-col gap-4 pt-4">
				<div class="flex items-center justify-between">
					<p class="text-sm text-muted-foreground">
						Disabling an account signs out its sessions and revokes its API tokens.
					</p>
					<Button onclick={() => (userOpen = true)}><UserPlus /> New account</Button>
				</div>
				<div class="overflow-x-auto border">
					<Table.Root>
						<Table.Header>
							<Table.Row>
								<Table.Head>Email</Table.Head>
								<Table.Head>Display name</Table.Head>
								<Table.Head>Role</Table.Head>
								<Table.Head>Status</Table.Head>
								<Table.Head>Last login</Table.Head>
								<Table.Head class="text-end">Actions</Table.Head>
							</Table.Row>
						</Table.Header>
						<Table.Body>
							{#each users as user (user.id)}
								<Table.Row>
									<Table.Cell class="font-mono text-xs">{user.username}</Table.Cell>
									<Table.Cell>{user.display_name}</Table.Cell>
									<Table.Cell>
										<select
											class="h-8 border border-input bg-transparent px-1 py-0 text-xs"
											value={user.role}
											onchange={(event) =>
												void updateUser(user, {
													role: event.currentTarget.value as 'user' | 'admin'
												})}
										>
											<option value="user">user</option>
											<option value="admin">admin</option>
										</select>
									</Table.Cell>
									<Table.Cell>
										<Badge variant={user.disabled ? 'secondary' : 'default'}>
											{user.disabled ? 'disabled' : 'active'}
										</Badge>
									</Table.Cell>
									<Table.Cell class="text-xs text-muted-foreground">
										{user.last_login_at ? relativeTime(user.last_login_at) : 'Never'}
									</Table.Cell>
									<Table.Cell class="text-end">
										<div class="flex justify-end gap-1">
											<Button variant="ghost" size="sm" onclick={() => openReset(user)}>
												<KeyRound /> Reset
											</Button>
											<Button
												variant="ghost"
												size="sm"
												onclick={() => void updateUser(user, { disabled: !user.disabled })}
											>
												{user.disabled ? 'Enable' : 'Disable'}
											</Button>
											<Button
												variant="ghost"
												size="icon-sm"
												aria-label="Delete account"
												onclick={() => void deleteUser(user)}
											>
												<Trash2 />
											</Button>
										</div>
									</Table.Cell>
								</Table.Row>
							{/each}
						</Table.Body>
					</Table.Root>
				</div>
			</Tabs.Content>

			<Tabs.Content value="audit" class="flex flex-col gap-4 pt-4">
				<div class="flex flex-wrap items-center gap-2">
					<Input
						class="h-9 max-w-sm"
						placeholder="Filter action, resource or person…"
						bind:value={auditQuery}
					/>
					<Button variant="outline" size="sm" onclick={() => void loadAll()}>
						<RefreshCw /> Refresh
					</Button>
					<span class="text-xs text-muted-foreground">
						{auditTotal} events · showing {filteredAudit.length}
					</span>
				</div>
				<div class="overflow-x-auto border">
					<Table.Root>
						<Table.Header>
							<Table.Row>
								<Table.Head>When</Table.Head>
								<Table.Head>Action</Table.Head>
								<Table.Head>Resource</Table.Head>
								<Table.Head>Person</Table.Head>
								<Table.Head>IP</Table.Head>
								<Table.Head>Detail</Table.Head>
							</Table.Row>
						</Table.Header>
						<Table.Body>
							{#each filteredAudit as event (event.id)}
								<Table.Row>
									<Table.Cell class="text-xs whitespace-nowrap text-muted-foreground">
										{formatDate(event.created_at)}
									</Table.Cell>
									<Table.Cell class="font-mono text-xs">{event.action}</Table.Cell>
									<Table.Cell class="text-xs">{event.resource_type}</Table.Cell>
									<Table.Cell class="text-xs">{event.user?.display_name ?? 'system'}</Table.Cell>
									<Table.Cell class="font-mono text-xs text-muted-foreground">
										{event.ip}
									</Table.Cell>
									<Table.Cell
										class="max-w-72 truncate font-mono text-[11px] text-muted-foreground"
										title={JSON.stringify(event.detail)}
									>
										{JSON.stringify(event.detail)}
									</Table.Cell>
								</Table.Row>
							{:else}
								<Table.Row>
									<Table.Cell colspan={6} class="py-10 text-center text-sm text-muted-foreground">
										No matching audit events.
									</Table.Cell>
								</Table.Row>
							{/each}
						</Table.Body>
					</Table.Root>
				</div>
			</Tabs.Content>
		</Tabs.Root>
	{/if}
</div>

<Dialog.Root bind:open={inviteOpen}>
	<Dialog.Content class="sm:max-w-lg">
		<form onsubmit={createInvite}>
			<Dialog.Header>
				<Dialog.Title>New invite</Dialog.Title>
				<Dialog.Description>
					The code is shown once in the list and can be copied at any time.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if inviteError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{inviteError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="invite-note">Note</Field.Label>
					<Input
						id="invite-note"
						placeholder="Who is this for?"
						maxlength={200}
						bind:value={inviteNote}
					/>
				</Field.Field>
				<div class="grid gap-4 sm:grid-cols-2">
					<Field.Field>
						<Field.Label for="invite-role">Account role</Field.Label>
						<select
							id="invite-role"
							class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
							bind:value={inviteRole}
						>
							<option value="user">User</option>
							<option value="admin">Administrator</option>
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="invite-uses">Maximum uses</Field.Label>
						<Input id="invite-uses" type="number" min={1} max={1000} bind:value={inviteUses} />
					</Field.Field>
					<Field.Field>
						<Field.Label for="invite-library">Join library</Field.Label>
						<select
							id="invite-library"
							class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
							bind:value={inviteLibrary}
						>
							<option value="">Do not join a library</option>
							{#each libraries as library (library.id)}<option value={library.id}>
									{library.name}
								</option>{/each}
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="invite-library-role">Library role</Field.Label>
						<select
							id="invite-library-role"
							class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
							bind:value={inviteLibraryRole}
							disabled={!inviteLibrary}
						>
							<option value="viewer">Viewer</option>
							<option value="editor">Editor</option>
							<option value="owner">Owner</option>
						</select>
					</Field.Field>
				</div>
				<Field.Field>
					<Field.Label for="invite-expiry">Expires at the end of</Field.Label>
					<Input id="invite-expiry" type="date" bind:value={inviteExpiry} />
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (inviteOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={inviteBusy}>Create invite</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root bind:open={userOpen}>
	<Dialog.Content class="sm:max-w-lg">
		<form onsubmit={createUser}>
			<Dialog.Header>
				<Dialog.Title>New account</Dialog.Title>
				<Dialog.Description>
					Use an invite instead when the person should register themselves.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if userError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{userError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="new-username">Email</Field.Label>
					<Input
						id="new-username"
						type="email"
						autocomplete="email"
						placeholder="you@lab.org"
						required
						maxlength={64}
						bind:value={newUsername}
					/>
				</Field.Field>
				<Field.Field>
					<Field.Label for="new-display">Display name</Field.Label>
					<Input id="new-display" bind:value={newDisplayName} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="new-password">Initial password</Field.Label>
					<Input
						id="new-password"
						type="password"
						required
						minlength={8}
						bind:value={newPassword}
					/>
				</Field.Field>
				<Field.Field>
					<Field.Label for="new-role">Role</Field.Label>
					<select
						id="new-role"
						class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
						bind:value={newRole}
					>
						<option value="user">User</option>
						<option value="admin">Administrator</option>
					</select>
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (userOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={userBusy}>Create account</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root bind:open={resetOpen}>
	<Dialog.Content class="sm:max-w-md">
		<form onsubmit={submitReset}>
			<Dialog.Header>
				<Dialog.Title>Reset password</Dialog.Title>
				<Dialog.Description>
					{resetTarget?.username} · all existing sessions will be signed out.
				</Dialog.Description>
			</Dialog.Header>
			<div class="py-4">
				<Field.Field>
					<Field.Label for="reset-password">New password</Field.Label>
					<Input
						id="reset-password"
						type="password"
						required
						minlength={8}
						bind:value={resetPassword}
					/>
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (resetOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={resetBusy || resetPassword.length < 8}>Reset</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
