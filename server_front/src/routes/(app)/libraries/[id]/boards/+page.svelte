<script lang="ts">
	import { getContext } from 'svelte';
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { relativeTime } from '#lib/format.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { Board } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import EmptyState from '#lib/components/empty-state.svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { KanbanSquare, LayoutGrid, Plus } from '@lucide/svelte';

	const libraryState = getContext<LibraryState>(LIBRARY_CONTEXT);
	const library = $derived(libraryState.library);
	const canEdit = $derived(
		library?.role === 'owner' || library?.role === 'editor' || auth.user?.role === 'admin'
	);

	let boards = $state<Board[]>([]);
	let loading = $state(true);
	let error = $state('');
	let open = $state(false);
	let name = $state('');
	let swimlane = $state('none');
	let busy = $state(false);
	let formError = $state('');

	async function load(): Promise<void> {
		if (!library) return;
		loading = true;
		error = '';
		try {
			const payload = await api<{ boards: Board[] }>(`/libraries/${library.id}/boards`);
			boards = payload.boards;
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		if (library) void load();
	});

	async function createBoard(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!library) return;
		busy = true;
		formError = '';
		try {
			await api(`/libraries/${library.id}/boards`, {
				method: 'POST',
				body: { name: name.trim(), swimlane }
			});
			open = false;
			name = '';
			await load();
			await libraryState.reload();
		} catch (caught) {
			formError = errorMessage(caught);
		} finally {
			busy = false;
		}
	}
</script>

<div class="flex flex-col gap-5">
	<PageHeader
		title="Boards"
		description="Plan the next experiment, move work through the queue and keep every decision visible."
	>
		<Button onclick={() => (open = true)} disabled={!canEdit}><Plus /> New board</Button>
	</PageHeader>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{:else if loading}
		<div class="grid place-items-center border py-20"><Spinner /></div>
	{:else if boards.length === 0}
		<EmptyState
			title="No boards yet"
			description="A board starts with Backlog, This week, In progress, Waiting and Done columns."
		>
			<Button onclick={() => (open = true)} disabled={!canEdit}>
				<LayoutGrid /> Create a board
			</Button>
		</EmptyState>
	{:else}
		<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
			{#each boards as board (board.id)}
				<a
					href={`/libraries/${library?.id}/boards/${board.id}`}
					class="group flex flex-col gap-4 border p-5 transition-colors hover:bg-muted/40"
				>
					<div class="flex items-start justify-between gap-3">
						<div class="flex size-9 items-center justify-center border bg-muted/40">
							<KanbanSquare class="size-4" />
						</div>
						<span class="text-xs text-muted-foreground">{board.task_count} tasks</span>
					</div>
					<div>
						<h2 class="font-semibold tracking-tight group-hover:underline">{board.name}</h2>
						<p class="mt-1 text-xs text-muted-foreground">
							{board.columns.length} columns · swimlane {board.swimlane}
						</p>
					</div>
					<div class="flex flex-wrap gap-1">
						{#each board.columns.slice(0, 6) as column (column.id)}
							<span
								class="inline-flex items-center gap-1 border px-1.5 py-0.5 text-[11px] text-muted-foreground"
							>
								<span class="size-1.5" style="background: {column.color}"></span>
								{column.name}
							</span>
						{/each}
					</div>
					<p class="mt-auto text-xs text-muted-foreground">
						{board.created_by_name} · updated {relativeTime(board.updated_at)}
					</p>
				</a>
			{/each}
		</div>
	{/if}
</div>

<Dialog.Root bind:open>
	<Dialog.Content class="sm:max-w-md">
		<form onsubmit={createBoard}>
			<Dialog.Header>
				<Dialog.Title>New board</Dialog.Title>
				<Dialog.Description>
					Default columns cover backlog through done; rename them later in the board settings.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if formError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{formError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="board-name">Name</Field.Label>
					<Input id="board-name" required maxlength={160} bind:value={name} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="board-swimlane">Swimlanes</Field.Label>
					<select
						id="board-swimlane"
						class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
						bind:value={swimlane}
					>
						<option value="none">None</option>
						<option value="priority">By priority</option>
						<option value="assignee">By assignee</option>
					</select>
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (open = false)}>Cancel</Button>
				<Button type="submit" disabled={busy || !name.trim()}>Create</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
