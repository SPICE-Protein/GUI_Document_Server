<script lang="ts">
	import { getContext } from 'svelte';
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { initials, formatDate } from '#lib/format.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { BriefUser, Role } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import * as Avatar from '#lib/components/ui/avatar/index.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Table from '#lib/components/ui/table/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { Trash2, UserPlus } from '@lucide/svelte';

	const libraryState = getContext<LibraryState>(LIBRARY_CONTEXT);

	interface Member {
		user: BriefUser;
		role: Role;
		joined_at: string;
		disabled: boolean;
	}

	let members = $state<Member[]>([]);
	let users = $state<BriefUser[]>([]);
	let loading = $state(true);
	let error = $state('');
	let addUserId = $state('');
	let addRole = $state<Role>('editor');
	let busy = $state(false);

	const library = $derived(libraryState.library);
	const canManage = $derived(library?.role === 'owner' || auth.user?.role === 'admin');
	const availableUsers = $derived(
		users.filter((user) => !members.some((member) => member.user.id === user.id))
	);

	async function load(): Promise<void> {
		if (!library) return;
		loading = true;
		error = '';
		try {
			const [memberPayload, userPayload] = await Promise.all([
				api<{ members: Member[] }>(`/libraries/${library.id}/members`),
				api<{ users: BriefUser[] }>('/users')
			]);
			members = memberPayload.members;
			users = userPayload.users;
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		if (library) void load();
	});

	async function addMember(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!library || !addUserId) return;
		busy = true;
		try {
			const payload = await api<{ member: Member }>(`/libraries/${library.id}/members`, {
				method: 'POST',
				body: { user_id: addUserId, role: addRole }
			});
			members = [...members, payload.member];
			addUserId = '';
			toasts.success('Member added.');
			await libraryState.reload();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			busy = false;
		}
	}

	async function changeRole(member: Member, role: Role): Promise<void> {
		if (!library) return;
		try {
			const payload = await api<{ member: Member }>(
				`/libraries/${library.id}/members/${member.user.id}`,
				{ method: 'PATCH', body: { role } }
			);
			members = members.map((item) => (item.user.id === member.user.id ? payload.member : item));
			toasts.success('Role updated.');
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function removeMember(member: Member): Promise<void> {
		if (!library) return;
		if (!confirm(`Remove ${member.user.display_name} from this library?`)) return;
		try {
			await api(`/libraries/${library.id}/members/${member.user.id}`, { method: 'DELETE' });
			members = members.filter((item) => item.user.id !== member.user.id);
			toasts.success('Member removed.');
			await libraryState.reload();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}
</script>

<div class="flex flex-col gap-5">
	<PageHeader
		title="Members"
		description="Library roles decide who may edit files and moderate discussions."
	/>

	{#if canManage}
		<form class="flex flex-col gap-3 border p-4 md:flex-row md:items-end" onsubmit={addMember}>
			<label class="flex flex-1 flex-col gap-1.5 text-sm">
				<span class="font-medium">Add member</span>
				<select
					class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
					bind:value={addUserId}
					required
				>
					<option value="">Select an account…</option>
					{#each availableUsers as user (user.id)}
						<option value={user.id}>
							{user.display_name} · {user.username ?? user.id.slice(-6)}
						</option>
					{/each}
				</select>
			</label>
			<label class="flex flex-col gap-1.5 text-sm">
				<span class="font-medium">Role</span>
				<select class="h-10 border border-input bg-transparent px-2 py-0 text-sm" bind:value={addRole}>
					<option value="viewer">Viewer</option>
					<option value="editor">Editor</option>
					<option value="owner">Owner</option>
				</select>
			</label>
			<Button type="submit" disabled={busy || !addUserId}>
				{#if busy}<Spinner />{/if}
				<UserPlus data-icon="inline-start" />
				Add
			</Button>
		</form>
	{/if}

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{/if}

	<div class="border">
		<Table.Root>
			<Table.Header>
				<Table.Row>
					<Table.Head>Member</Table.Head>
					<Table.Head>Role</Table.Head>
					<Table.Head>Joined</Table.Head>
					{#if canManage}<Table.Head class="text-end">Actions</Table.Head>{/if}
				</Table.Row>
			</Table.Header>
			<Table.Body>
				{#if loading}
					<Table.Row><Table.Cell colspan={4}><Spinner /></Table.Cell></Table.Row>
				{:else}
					{#each members as member (member.user.id)}
						<Table.Row>
							<Table.Cell>
								<div class="flex items-center gap-3">
									<Avatar.Root class="size-8 rounded-none">
										<Avatar.Fallback class="rounded-none text-xs">
											{initials(member.user.display_name)}
										</Avatar.Fallback>
									</Avatar.Root>
									<div>
										<p class="font-medium">{member.user.display_name}</p>
										<p class="text-xs text-muted-foreground">
											{member.user.username ?? member.user.id.slice(-8)}
										</p>
									</div>
									{#if member.disabled}<Badge variant="secondary">disabled</Badge>{/if}
								</div>
							</Table.Cell>
							<Table.Cell>
								{#if canManage}
									<select
										class="h-9 border border-input bg-transparent px-2 py-0 text-sm"
										value={member.role}
										onchange={(event) => void changeRole(member, event.currentTarget.value as Role)}
									>
										<option value="viewer">Viewer</option>
										<option value="editor">Editor</option>
										<option value="owner">Owner</option>
									</select>
								{:else}
									<Badge variant="secondary">{member.role}</Badge>
								{/if}
							</Table.Cell>
							<Table.Cell class="text-muted-foreground">{formatDate(member.joined_at)}</Table.Cell>
							{#if canManage}
								<Table.Cell class="text-end">
									<Button
										variant="ghost"
										size="icon-sm"
										onclick={() => void removeMember(member)}
										aria-label={`Remove ${member.user.display_name}`}
									>
										<Trash2 />
									</Button>
								</Table.Cell>
							{/if}
						</Table.Row>
					{/each}
				{/if}
			</Table.Body>
		</Table.Root>
	</div>
</div>
