<script lang="ts">
	import { api, errorMessage } from '#lib/api/client.js';
	import { relativeTime } from '#lib/format.js';
	import type { Board, Library } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import EmptyState from '#lib/components/empty-state.svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { KanbanSquare, Search } from '@lucide/svelte';

	interface GlobalBoard extends Board {
		library_name: string;
	}

	let items = $state<GlobalBoard[]>([]);
	let loading = $state(true);
	let error = $state('');
	let query = $state('');

	const visible = $derived(
		query.trim()
			? items.filter((board) => {
					const needle = query.trim().toLowerCase();
					return (
						board.name.toLowerCase().includes(needle) ||
						board.library_name.toLowerCase().includes(needle)
					);
				})
			: items
	);

	async function load(): Promise<void> {
		loading = true;
		error = '';
		try {
			const payload = await api<{ libraries: Library[] }>('/libraries');
			const results = await Promise.all(
				payload.libraries.map(async (library) => {
					try {
						const boards = await api<{ boards: Board[] }>(`/libraries/${library.id}/boards`);
						return boards.boards.map((board) => ({ ...board, library_name: library.name }));
					} catch {
						return [];
					}
				})
			);
			items = results.flat().sort((a, b) => b.updated_at.localeCompare(a.updated_at));
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		void load();
	});
</script>

<div class="flex flex-col gap-5">
	<PageHeader title="Boards" description="Every task board across your libraries.">
		<div class="relative">
			<Search
				class="pointer-events-none absolute start-2 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
			/>
			<Input class="h-9 w-64 ps-8" placeholder="Filter boards…" bind:value={query} />
		</div>
		<Button variant="outline" href="/libraries">Browse libraries</Button>
	</PageHeader>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{:else if loading}
		<div class="grid place-items-center border py-20"><Spinner /></div>
	{:else if visible.length === 0}
		<EmptyState
			title={query ? 'No matching boards' : 'No boards yet'}
			description={query
				? 'Try a different word or clear the filter.'
				: 'Open a library and create a board to plan the next experiment.'}
		/>
	{:else}
		<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
			{#each visible as board (board.id)}
				<a
					href={`/libraries/${board.library_id}/boards/${board.id}`}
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
						<p class="mt-1 text-xs text-muted-foreground">{board.library_name}</p>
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
						updated {relativeTime(board.updated_at)}
					</p>
				</a>
			{/each}
		</div>
	{/if}
</div>
