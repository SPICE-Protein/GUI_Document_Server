<script lang="ts">
	import { api, errorMessage } from '#lib/api/client.js';
	import { relativeTime } from '#lib/format.js';
	import type { Library, Thread } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import EmptyState from '#lib/components/empty-state.svelte';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { CheckCircle2, Lock, MessageSquare, Pin, Search } from '@lucide/svelte';

	interface GlobalThread extends Thread {
		library_name: string;
	}

	let items = $state<GlobalThread[]>([]);
	let loading = $state(true);
	let error = $state('');
	let query = $state('');

	const visible = $derived(
		query.trim()
			? items.filter((thread) => {
					const needle = query.trim().toLowerCase();
					return (
						thread.title.toLowerCase().includes(needle) ||
						thread.library_name.toLowerCase().includes(needle) ||
						thread.author.display_name.toLowerCase().includes(needle)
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
						const threads = await api<{ threads: Thread[] }>(`/libraries/${library.id}/threads`, {
							query: { limit: 200 }
						});
						return threads.threads.map((thread) => ({ ...thread, library_name: library.name }));
					} catch {
						return [];
					}
				})
			);
			items = results.flat().sort((a, b) => b.last_post_at.localeCompare(a.last_post_at));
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
	<PageHeader
		title="Threads"
		description="Every conversation across the libraries you belong to, newest activity first."
	>
		<div class="relative">
			<Search
				class="pointer-events-none absolute start-2 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
			/>
			<Input class="h-9 w-64 ps-8" placeholder="Filter threads…" bind:value={query} />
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
			title={query ? 'No matching threads' : 'No threads yet'}
			description={query
				? 'Try a different word or clear the filter.'
				: 'Open a library and start a thread to see it here.'}
		/>
	{:else}
		<div class="divide-y border">
			{#each visible as thread (thread.id)}
				<a
					href={`/libraries/${thread.library_id}/threads/${thread.id}`}
					class="flex flex-col gap-2 px-4 py-3 transition-colors hover:bg-muted/40"
				>
					<div class="flex min-w-0 items-start gap-2">
						{#if thread.pinned}<Pin class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />{/if}
						{#if thread.solved}<CheckCircle2
								class="mt-0.5 size-3.5 shrink-0 text-emerald-600"
							/>{/if}
						<span class="min-w-0 flex-1 font-medium">{thread.title}</span>
						{#if thread.unread > 0}<Badge>{thread.unread} new</Badge>{/if}
						{#if thread.locked}<Lock class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />{/if}
					</div>
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
						<span class="inline-flex items-center gap-1 border px-1.5 py-0.5">
							{thread.library_name}
						</span>
						{#if thread.category_name}<span>{thread.category_name}</span>{/if}
						<span>{thread.author.display_name}</span>
						<span class="inline-flex items-center gap-1">
							<MessageSquare class="size-3" />{thread.post_count}
						</span>
						<span>{relativeTime(thread.last_post_at)}</span>
					</div>
				</a>
			{/each}
		</div>
		<p class="text-xs text-muted-foreground">
			Showing {visible.length} thread{visible.length === 1 ? '' : 's'} from {items.length} loaded. At
			most the 200 newest threads per library are loaded.
		</p>
	{/if}
</div>
