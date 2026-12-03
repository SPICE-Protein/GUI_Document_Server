<script lang="ts">
	import { getContext } from 'svelte';
	import { goto } from '$app/navigation';
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { relativeTime } from '#lib/format.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { Thread, ThreadCategory } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import EmptyState from '#lib/components/empty-state.svelte';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import { Lock, MessageSquare, Pin, Plus, Search, CheckCircle2, Tags } from '@lucide/svelte';

	const libraryState = getContext<LibraryState>(LIBRARY_CONTEXT);
	const library = $derived(libraryState.library);
	const canEdit = $derived(
		library?.role === 'owner' || library?.role === 'editor' || auth.user?.role === 'admin'
	);

	let threads = $state<Thread[]>([]);
	let categories = $state<ThreadCategory[]>([]);
	let total = $state(0);
	let loading = $state(true);
	let error = $state('');

	let category = $state('all');
	let query = $state('');
	let filter = $state('all');

	let composeOpen = $state(false);
	let composeTitle = $state('');
	let composeBody = $state('');
	let composeCategory = $state('none');
	let composeBusy = $state(false);
	let composeError = $state('');

	let categoryOpen = $state(false);
	let categoryName = $state('');
	let categoryBusy = $state(false);
	let categoryError = $state('');

	async function load(): Promise<void> {
		if (!library) return;
		loading = true;
		error = '';
		try {
			const params: Record<string, string | number | boolean | undefined> = {
				limit: 100,
				q: query.trim() || undefined,
				category_id: category === 'all' ? undefined : category,
				unread_only: filter === 'unread' ? true : undefined,
				mine: filter === 'mine' ? true : undefined,
				solved: filter === 'solved' ? true : filter === 'unsolved' ? false : undefined
			};
			const payload = await api<{ threads: Thread[]; total: number }>(
				`/libraries/${library.id}/threads`,
				{ query: params }
			);
			threads = payload.threads;
			total = payload.total;
			const cats = await api<{ categories: ThreadCategory[] }>(
				`/libraries/${library.id}/thread-categories`
			);
			categories = cats.categories;
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		if (library) void load();
	});

	async function createThread(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!library) return;
		composeBusy = true;
		composeError = '';
		try {
			const payload = await api<{ thread: Thread }>(`/libraries/${library.id}/threads`, {
				method: 'POST',
				body: {
					title: composeTitle.trim(),
					body_md: composeBody.trim(),
					category_id: composeCategory === 'none' ? null : composeCategory
				}
			});
			composeOpen = false;
			composeTitle = '';
			composeBody = '';
			await libraryState.reload();
			await goto(`/libraries/${library.id}/threads/${payload.thread.id}`);
		} catch (caught) {
			composeError = errorMessage(caught);
		} finally {
			composeBusy = false;
		}
	}

	async function createCategory(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!library) return;
		categoryBusy = true;
		categoryError = '';
		try {
			await api(`/libraries/${library.id}/thread-categories`, {
				method: 'POST',
				body: { name: categoryName.trim(), position: categories.length }
			});
			categoryName = '';
			await load();
			toasts.success('Category created.');
		} catch (caught) {
			categoryError = errorMessage(caught);
		} finally {
			categoryBusy = false;
		}
	}

	const filters = [
		{ value: 'all', label: 'All' },
		{ value: 'unread', label: 'Unread' },
		{ value: 'mine', label: 'Mine' },
		{ value: 'unsolved', label: 'Open' },
		{ value: 'solved', label: 'Solved' }
	];
</script>

<div class="flex flex-col gap-5">
	<PageHeader
		title="Threads"
		description="Ask, answer and keep the reasoning next to the files it belongs to."
	>
		<Button variant="outline" onclick={() => (categoryOpen = true)} disabled={!canEdit}>
			<Tags /> Categories
		</Button>
		<Button onclick={() => (composeOpen = true)}><Plus /> New thread</Button>
	</PageHeader>

	<div class="flex flex-wrap items-center gap-2">
		<button
			type="button"
			class="border px-3 py-1.5 text-xs font-medium {category === 'all'
				? 'bg-primary text-primary-foreground'
				: 'hover:bg-muted'}"
			onclick={() => {
				category = 'all';
				void load();
			}}
		>
			All categories
		</button>
		{#each categories as item (item.id)}
			<button
				type="button"
				class="border px-3 py-1.5 text-xs font-medium {category === item.id
					? 'bg-primary text-primary-foreground'
					: 'hover:bg-muted'}"
				onclick={() => {
					category = item.id;
					void load();
				}}
			>
				{item.name}
				<span class="ms-1 opacity-60">{item.thread_count ?? 0}</span>
			</button>
		{/each}
	</div>

	<div class="flex flex-col gap-3 border p-3 md:flex-row md:items-center">
		<form
			class="flex min-w-0 flex-1 items-center gap-2"
			onsubmit={(event) => {
				event.preventDefault();
				void load();
			}}
		>
			<div class="relative min-w-0 flex-1">
				<Search
					class="pointer-events-none absolute start-2 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
				/>
				<Input class="h-9 ps-8" placeholder="Search titles and replies…" bind:value={query} />
			</div>
			<Button type="submit" variant="outline" size="sm">Search</Button>
		</form>
		<div class="flex flex-wrap gap-1">
			{#each filters as item (item.value)}
				<button
					type="button"
					class="px-2.5 py-1 text-xs {filter === item.value
						? 'bg-muted font-semibold'
						: 'text-muted-foreground hover:text-foreground'}"
					onclick={() => {
						filter = item.value;
						void load();
					}}
				>
					{item.label}
				</button>
			{/each}
		</div>
	</div>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{/if}

	{#if loading}
		<div class="grid place-items-center border py-20"><Spinner /></div>
	{:else if threads.length === 0}
		<EmptyState
			title="No threads here"
			description="Start the first conversation in this library. File attachments are referenced by metadata only."
		>
			<Button onclick={() => (composeOpen = true)}><Plus /> New thread</Button>
		</EmptyState>
	{:else}
		<div class="divide-y border">
			{#each threads as thread (thread.id)}
				<a
					href={`/libraries/${library?.id}/threads/${thread.id}`}
					class="flex flex-col gap-2 px-4 py-3 transition-colors hover:bg-muted/40"
				>
					<div class="flex min-w-0 items-start gap-2">
						{#if thread.pinned}<Pin class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />{/if}
						{#if thread.solved}<CheckCircle2
								class="mt-0.5 size-3.5 shrink-0 text-emerald-600"
							/>{/if}
						<span class="min-w-0 flex-1 font-medium">{thread.title}</span>
						{#if thread.unread > 0}
							<Badge>{thread.unread} new</Badge>
						{/if}
						{#if thread.locked}<Lock class="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />{/if}
					</div>
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
						{#if thread.category_name}<span>{thread.category_name}</span>{/if}
						<span>{thread.author.display_name}</span>
						<span class="inline-flex items-center gap-1">
							<MessageSquare class="size-3" />{thread.post_count}
						</span>
						<span>last reply {thread.last_post_author || thread.author.display_name}</span>
						<span>{relativeTime(thread.last_post_at)}</span>
					</div>
				</a>
			{/each}
		</div>
		<p class="text-xs text-muted-foreground">{threads.length} of {total} threads</p>
	{/if}
</div>

<Dialog.Root bind:open={composeOpen}>
	<Dialog.Content class="sm:max-w-2xl">
		<form onsubmit={createThread}>
			<Dialog.Header>
				<Dialog.Title>New thread</Dialog.Title>
				<Dialog.Description>
					Plain text is kept exactly as written, line breaks included.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if composeError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{composeError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="thread-title">Title</Field.Label>
					<Input id="thread-title" required maxlength={240} bind:value={composeTitle} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="thread-category">Category</Field.Label>
					<select
						id="thread-category"
						class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
						bind:value={composeCategory}
					>
						<option value="none">No category</option>
						{#each categories as item (item.id)}
							<option value={item.id}>{item.name}</option>
						{/each}
					</select>
				</Field.Field>
				<Field.Field>
					<Field.Label for="thread-body">First post</Field.Label>
					<Textarea id="thread-body" required rows={10} bind:value={composeBody} />
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (composeOpen = false)}>
					Cancel
				</Button>
				<Button type="submit" disabled={composeBusy || !composeTitle.trim() || !composeBody.trim()}>
					{#if composeBusy}<Spinner />{/if}
					Post thread
				</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root bind:open={categoryOpen}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Categories</Dialog.Title>
			<Dialog.Description>Categories organise threads across the library.</Dialog.Description>
		</Dialog.Header>
		<div class="grid gap-4 py-4">
			{#if categoryError}
				<div
					class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
				>
					{categoryError}
				</div>
			{/if}
			<div class="divide-y border">
				{#each categories as item (item.id)}
					<div class="flex items-center justify-between px-3 py-2 text-sm">
						<span>{item.name}</span>
						<span class="text-xs text-muted-foreground">{item.thread_count ?? 0} threads</span>
					</div>
				{:else}
					<p class="px-3 py-4 text-sm text-muted-foreground">No categories yet.</p>
				{/each}
			</div>
			{#if canEdit}
				<form class="flex gap-2" onsubmit={createCategory}>
					<Input placeholder="New category name" bind:value={categoryName} maxlength={120} />
					<Button type="submit" disabled={categoryBusy || !categoryName.trim()}>Add</Button>
				</form>
			{/if}
		</div>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => (categoryOpen = false)}>Close</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
