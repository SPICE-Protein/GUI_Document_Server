<script lang="ts">
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { api, errorMessage } from '#lib/api/client.js';
	import { libraries } from '#lib/libraries.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import EmptyState from '#lib/components/empty-state.svelte';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import { FolderOpen, MessagesSquare, FolderKanban, Users } from '@lucide/svelte';

	let createOpen = $state(false);
	let name = $state('');
	let description = $state('');
	let busy = $state(false);
	let error = $state('');

	$effect(() => {
		if (page.url.searchParams.has('new')) createOpen = true;
	});

	async function create(event: SubmitEvent) {
		event.preventDefault();
		busy = true;
		error = '';
		try {
			const payload = await api<{ library: Parameters<typeof libraries.upsert>[0] }>('/libraries', {
				method: 'POST',
				body: { name: name.trim(), description: description.trim() }
			});
			libraries.upsert(payload.library);
			toasts.success(`Library “${payload.library.name}” created.`);
			createOpen = false;
			await goto(`/libraries/${payload.library.id}/files`);
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			busy = false;
		}
	}
</script>

<div class="mx-auto flex w-full max-w-7xl flex-col gap-6">
	<PageHeader
		title="Libraries"
		description="Every library has its own files, threads, project boards and membership."
	>
		<Button onclick={() => (createOpen = true)}>New library</Button>
	</PageHeader>

	{#if libraries.loading && libraries.items.length === 0}
		<div class="flex justify-center py-20"><Spinner class="size-6 text-muted-foreground" /></div>
	{:else if libraries.items.length === 0}
		<EmptyState
			title="No libraries yet"
			description="Create a library for a project, a paper or the whole lab. You can invite members afterwards."
		>
			<Button onclick={() => (createOpen = true)}>Create a library</Button>
		</EmptyState>
	{:else}
		<div class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
			{#each libraries.items as library (library.id)}
				<Card.Root class="flex flex-col transition-colors hover:border-primary/60">
					<Card.Header>
						<div class="flex items-start justify-between gap-3">
							<Card.Title class="text-base">{library.name}</Card.Title>
							<Badge variant="secondary">{library.role}</Badge>
						</div>
						<Card.Description class="line-clamp-2 min-h-10">
							{library.description || 'No description yet.'}
						</Card.Description>
					</Card.Header>
					<Card.Content class="flex-1">
						<div class="grid grid-cols-2 gap-3 text-xs text-muted-foreground">
							<span class="flex items-center gap-1.5">
								<FolderOpen class="size-3.5" />{library.document_count ?? 0} files
							</span>
							<span class="flex items-center gap-1.5">
								<Users class="size-3.5" />{library.member_count ?? 0} members
							</span>
							<span class="flex items-center gap-1.5">
								<MessagesSquare class="size-3.5" />threads
							</span>
							<span class="flex items-center gap-1.5"><FolderKanban class="size-3.5" />boards</span>
						</div>
					</Card.Content>
					<Card.Footer class="justify-between">
						<span class="text-xs text-muted-foreground">
							Created {new Date(library.created_at).toLocaleDateString()}
						</span>
						<Button href={`/libraries/${library.id}/files`} size="sm" variant="outline">
							Open
						</Button>
					</Card.Footer>
				</Card.Root>
			{/each}
		</div>
	{/if}
</div>

<Dialog.Root bind:open={createOpen}>
	<Dialog.Content class="sm:max-w-md">
		<form onsubmit={create}>
			<Dialog.Header>
				<Dialog.Title>New library</Dialog.Title>
				<Dialog.Description>
					You become the owner. Add members after the library exists.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if error}
					<p
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{error}
					</p>
				{/if}
				<Field.Field>
					<Field.Label for="library-name">Name</Field.Label>
					<Input id="library-name" required bind:value={name} placeholder="Plasmid collection" />
				</Field.Field>
				<Field.Field>
					<Field.Label for="library-description">Description</Field.Label>
					<Textarea
						id="library-description"
						bind:value={description}
						rows={3}
						placeholder="What belongs here?"
					/>
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (createOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={busy}>
					{#if busy}<Spinner />{/if}
					Create library
				</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
