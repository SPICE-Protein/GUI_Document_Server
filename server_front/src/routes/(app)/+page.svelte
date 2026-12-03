<script lang="ts">
	import { untrack } from 'svelte';
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { libraries } from '#lib/libraries.svelte.js';
	import { formatDate, humanEvent } from '#lib/format.js';
	import type { ChangeEvent, Library } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import EmptyState from '#lib/components/empty-state.svelte';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';
	import { Skeleton } from '#lib/components/ui/skeleton/index.js';
	import {
		ArrowRight,
		FolderOpen,
		Library as LibraryIcon,
		MessagesSquare,
		FolderKanban
	} from '@lucide/svelte';

	interface LibraryDetail extends Library {
		counts: {
			members: number;
			documents: number;
			folders: number;
			threads: number;
			boards: number;
			posts: number;
			tasks: number;
			bytes: number;
		};
	}

	let details = $state<LibraryDetail[]>([]);
	let events = $state<ChangeEvent[]>([]);
	let loading = $state(true);
	let error = $state('');

	const totals = $derived.by(() => {
		const counts = { documents: 0, threads: 0, boards: 0, tasks: 0, members: 0 };
		for (const library of details) {
			counts.documents += library.counts.documents ?? 0;
			counts.threads += library.counts.threads ?? 0;
			counts.boards += library.counts.boards ?? 0;
			counts.tasks += library.counts.tasks ?? 0;
			counts.members += library.counts.members ?? 0;
		}
		return counts;
	});

	async function load(): Promise<void> {
		loading = true;
		error = '';
		try {
			await libraries.load(true);
			const [libraryDetails, eventPayload] = await Promise.all([
				Promise.all(
					libraries.items.map((library) =>
						api<{ library: LibraryDetail }>(`/libraries/${library.id}`)
					)
				),
				api<{ events: ChangeEvent[] }>('/events', { query: { limit: 12 } })
			]);
			details = libraryDetails.map((item) => item.library);
			events = eventPayload.events;
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		const user = auth.user;
		if (!user) return;
		// load() reads the shared store's loading/loaded flags. Tracking those
		// here would make the effect re-run on every fetch and reload in a loop.
		untrack(() => void load());
	});

	function count(value: number, singular: string): string {
		return `${value} ${value === 1 ? singular : `${singular}s`}`;
	}

	const statCards = $derived([
		{ label: 'Libraries', value: libraries.items.length, icon: LibraryIcon },
		{ label: 'Documents', value: totals.documents, icon: FolderOpen },
		{ label: 'Threads', value: totals.threads, icon: MessagesSquare },
		{ label: 'Open tasks', value: totals.tasks, icon: FolderKanban }
	]);
</script>

<div class="mx-auto flex w-full max-w-7xl flex-col gap-8">
	<PageHeader
		title={`Welcome back, ${auth.user?.display_name ?? 'researcher'}`}
		description={auth.server?.description ||
			'Shared protocols, figures and notes for the lab. Files are edited in SPICE GUI; this server coordinates them.'}
	>
		<Button href="/libraries?new=1">New library</Button>
	</PageHeader>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
			<button class="ms-2 underline" onclick={() => void load()}>Retry</button>
		</div>
	{/if}

	<section class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
		{#each statCards as card (card.label)}
			<Card.Root>
				<Card.Content class="flex items-start justify-between gap-4 py-5">
					<div>
						<p class="text-xs font-semibold tracking-widest text-muted-foreground uppercase">
							{card.label}
						</p>
						{#if loading}
							<Skeleton class="mt-3 h-8 w-14" />
						{:else}
							<p class="mt-2 text-3xl font-semibold tabular-nums">{card.value}</p>
						{/if}
					</div>
					<div class="flex size-10 items-center justify-center border bg-muted/40">
						<card.icon class="size-4 text-muted-foreground" />
					</div>
				</Card.Content>
			</Card.Root>
		{/each}
	</section>

	<div class="grid gap-8 xl:grid-cols-[1.5fr_1fr]">
		<section class="flex flex-col gap-4">
			<div class="flex items-center justify-between">
				<h2 class="text-sm font-semibold tracking-widest text-muted-foreground uppercase">
					Your libraries
				</h2>
				<Button href="/libraries" variant="link" size="sm">All libraries</Button>
			</div>

			{#if loading}
				<div class="grid gap-4 sm:grid-cols-2">
					{#each [0, 1, 2, 3] as index (index)}
						<Skeleton class="h-36 w-full" />
					{/each}
				</div>
			{:else if details.length === 0}
				<EmptyState
					title="No libraries yet"
					description="A library groups files, threads and boards for one project or the whole lab."
				>
					<Button href="/libraries?new=1">Create the first library</Button>
				</EmptyState>
			{:else}
				<div class="grid gap-4 sm:grid-cols-2">
					{#each details as library (library.id)}
						<Card.Root class="transition-colors hover:border-primary/60">
							<Card.Header>
								<div class="flex items-start justify-between gap-3">
									<Card.Title class="truncate text-base">{library.name}</Card.Title>
									<Badge variant="secondary">{library.role}</Badge>
								</div>
								<Card.Description class="line-clamp-2 min-h-10">
									{library.description || 'No description yet.'}
								</Card.Description>
							</Card.Header>
							<Card.Content class="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
								<span>{count(library.counts.documents, 'file')}</span>
								<span>{count(library.counts.threads, 'thread')}</span>
								<span>{count(library.counts.boards, 'board')}</span>
								<span>{count(library.counts.members, 'member')}</span>
							</Card.Content>
							<Card.Footer class="justify-end">
								<Button href={`/libraries/${library.id}/files`} variant="ghost" size="sm">
									Open
									<ArrowRight data-icon="inline-end" />
								</Button>
							</Card.Footer>
						</Card.Root>
					{/each}
				</div>
			{/if}
		</section>

		<section class="flex flex-col gap-4">
			<h2 class="text-sm font-semibold tracking-widest text-muted-foreground uppercase">
				Recent activity
			</h2>
			<div class="divide-y border">
				{#if loading}
					{#each [0, 1, 2, 3, 4] as index (index)}
						<div class="px-4 py-3"><Skeleton class="h-4 w-3/4" /></div>
					{/each}
				{:else if events.length === 0}
					<div class="px-4 py-8 text-center text-sm text-muted-foreground">No activity yet.</div>
				{:else}
					{#each events as event (event.id)}
						<div class="flex flex-col gap-0.5 px-4 py-3">
							<p class="text-sm">
								<span class="font-medium">{event.actor_name || 'Someone'}</span>
								<span class="text-muted-foreground"> · {humanEvent(event.type)}</span>
							</p>
							<p class="text-xs text-muted-foreground">{formatDate(event.created_at)}</p>
						</div>
					{/each}
				{/if}
			</div>
		</section>
	</div>
</div>
