<script lang="ts">
	import { page } from '$app/state';
	import { setContext } from 'svelte';
	import { api, errorMessage } from '#lib/api/client.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { LibraryDetail } from '#lib/api/types.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { formatSize } from '#lib/format.js';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	function count(count: number, singular: string): string {
		return `${count} ${count === 1 ? singular : `${singular}s`}`;
	}

	const state = $state<LibraryState>({
		library: null,
		loading: true,
		error: '',
		reload: async () => {}
	});
	setContext(LIBRARY_CONTEXT, state);

	let requested = '';

	async function load(id: string): Promise<void> {
		state.loading = true;
		state.error = '';
		try {
			const payload = await api<{ library: LibraryDetail }>(`/libraries/${id}`);
			state.library = payload.library;
		} catch (caught) {
			state.error = errorMessage(caught);
		} finally {
			state.loading = false;
		}
	}
	state.reload = async () => {
		if (requested) await load(requested);
	};

	$effect(() => {
		const id = page.params.id ?? '';
		if (id && id !== requested) {
			requested = id;
			void load(id);
		}
	});

	const tabs = [
		{ href: 'files', label: 'Files' },
		{ href: 'threads', label: 'Threads' },
		{ href: 'boards', label: 'Boards' },
		{ href: 'inventory', label: 'Inventory' },
		{ href: 'members', label: 'Members' }
	];
</script>

<div class="mx-auto flex w-full max-w-7xl flex-col gap-6">
	{#if state.loading && !state.library}
		<div class="flex justify-center py-20"><Spinner class="size-6 text-muted-foreground" /></div>
	{:else if state.error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{state.error}
		</div>
	{:else if state.library}
		<div class="flex flex-col gap-5 border-b pb-5">
			<div class="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
				<div>
					<div class="flex flex-wrap items-center gap-2">
						<h1 class="text-2xl font-semibold tracking-tight">{state.library.name}</h1>
						<Badge variant="secondary">{state.library.role}</Badge>
					</div>
					<p class="mt-1 max-w-3xl text-sm text-muted-foreground">
						{state.library.description || 'No description yet.'}
					</p>
				</div>
				<div class="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
					<span>{count(state.library.counts.documents, 'file')}</span>
					<span>{count(state.library.counts.folders, 'folder')}</span>
					<span>{count(state.library.counts.threads, 'thread')}</span>
					<span>{count(state.library.counts.boards, 'board')}</span>
					<span>{count(state.library.counts.inventory, 'item')}</span>
					<span>{formatSize(state.library.counts.bytes)}</span>
				</div>
			</div>
			<nav class="flex flex-wrap gap-1">
				{#each tabs as tab (tab.href)}
					<a
						href={`/libraries/${state.library.id}/${tab.href}`}
						class="border-b-2 px-3 py-2 text-sm transition-colors {page.url.pathname.endsWith(
							`/${tab.href}`
						)
							? 'border-foreground font-medium text-foreground'
							: 'border-transparent text-muted-foreground hover:text-foreground'}"
					>
						{tab.label}
					</a>
				{/each}
			</nav>
		</div>
		{@render children()}
	{/if}
</div>
