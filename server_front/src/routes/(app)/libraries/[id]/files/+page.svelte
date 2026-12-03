<script lang="ts">
	import { getContext } from 'svelte';
	import { ApiError, api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { fileKindLabel, formatDate, formatSize, relativeTime } from '#lib/format.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { DocumentItem, Folder, DocumentVersion } from '#lib/api/types.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import * as Alert from '#lib/components/ui/alert/index.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as DropdownMenu from '#lib/components/ui/dropdown-menu/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import * as Table from '#lib/components/ui/table/index.js';
	import {
		ChevronRight,
		File,
		FileImage,
		FileSpreadsheet,
		FileText,
		Folder as FolderIcon,
		FolderPlus,
		History,
		Lock,
		MoreHorizontal,
		Pencil,
		Search,
		Trash2,
		FolderInput,
		UploadCloud
	} from '@lucide/svelte';

	const libraryState = getContext<LibraryState>(LIBRARY_CONTEXT);
	const library = $derived(libraryState.library);
	const canEdit = $derived(
		library?.role === 'owner' || library?.role === 'editor' || auth.user?.role === 'admin'
	);

	let folders = $state<Folder[]>([]);
	let documents = $state<DocumentItem[]>([]);
	let documentTotal = $state(0);
	let currentFolder = $state<string | null>(null);
	let search = $state('');
	let loading = $state(true);
	let error = $state('');

	let nameDialogOpen = $state(false);
	let nameTarget = $state<{
		kind: 'folder' | 'document';
		id?: string;
		name: string;
		parentId: string | null;
	} | null>(null);
	let nameValue = $state('');
	let nameBusy = $state(false);
	let nameError = $state('');

	let moveOpen = $state(false);
	let moveTarget = $state<DocumentItem | null>(null);
	let moveFolder = $state('root');
	let moveBusy = $state(false);

	let versionsOpen = $state(false);
	let versionsTarget = $state<DocumentItem | null>(null);
	let versions = $state<DocumentVersion[]>([]);
	let versionsLoading = $state(false);

	const folderRows = $derived.by(() => {
		const byParent: Record<string, Folder[]> = {};
		for (const folder of folders) {
			const key = folder.parent_id ?? 'root';
			(byParent[key] ??= []).push(folder);
		}
		for (const list of Object.values(byParent)) list.sort((a, b) => a.name.localeCompare(b.name));
		const rows: { folder: Folder; depth: number }[] = [];
		const walk = (parent: string, depth: number) => {
			for (const folder of byParent[parent] ?? []) {
				rows.push({ folder, depth });
				walk(folder.id, depth + 1);
			}
		};
		walk('root', 0);
		return rows;
	});

	const breadcrumb = $derived.by(() => {
		const path: Folder[] = [];
		let cursor = currentFolder;
		const seen: string[] = [];
		while (cursor && !seen.includes(cursor)) {
			seen.push(cursor);
			const folder = folders.find((item) => item.id === cursor);
			if (!folder) break;
			path.unshift(folder);
			cursor = folder.parent_id;
		}
		return path;
	});

	async function loadFolders(): Promise<void> {
		if (!library) return;
		const payload = await api<{ folders: Folder[] }>(`/libraries/${library.id}/folders`);
		folders = payload.folders;
		if (currentFolder && !folders.some((folder) => folder.id === currentFolder)) {
			currentFolder = null;
		}
	}

	async function loadDocuments(): Promise<void> {
		if (!library) return;
		const payload = await api<{ documents: DocumentItem[]; total: number }>(
			`/libraries/${library.id}/documents`,
			{
				query: { folder_id: currentFolder ?? 'root', limit: 300, q: search || undefined }
			}
		);
		documents = payload.documents;
		documentTotal = payload.total;
	}

	async function load(): Promise<void> {
		if (!library) return;
		loading = true;
		error = '';
		try {
			await Promise.all([loadFolders(), loadDocuments()]);
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		if (library) void load();
	});

	async function refreshCounts(): Promise<void> {
		await libraryState.reload();
	}

	function openCurrentFolder(id: string | null): void {
		currentFolder = id;
		void load();
	}

	function openNameDialog(target: {
		kind: 'folder' | 'document';
		id?: string;
		name: string;
		parentId: string | null;
	}): void {
		nameTarget = target;
		nameValue = target.name;
		nameError = '';
		nameDialogOpen = true;
	}

	async function submitName(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!nameTarget) return;
		nameBusy = true;
		nameError = '';
		try {
			const name = nameValue.trim();
			if (nameTarget.kind === 'document' && nameTarget.id) {
				await api(`/documents/${nameTarget.id}`, { method: 'PATCH', body: { name } });
			} else if (nameTarget.kind === 'folder' && nameTarget.id) {
				await api(`/folders/${nameTarget.id}`, { method: 'PATCH', body: { name } });
			} else if (library) {
				await api(`/libraries/${library.id}/folders`, {
					method: 'POST',
					body: { name, parent_id: nameTarget.parentId ?? currentFolder }
				});
			}
			nameDialogOpen = false;
			await load();
			await libraryState.reload();
			toasts.success(
				nameTarget.kind === 'folder' && !nameTarget.id ? 'Folder created.' : 'Renamed.'
			);
		} catch (caught) {
			nameError = errorMessage(caught);
		} finally {
			nameBusy = false;
		}
	}

	async function deleteFolder(folder: Folder): Promise<void> {
		if (!confirm(`Delete folder “${folder.name}”?`)) return;
		try {
			await api(`/folders/${folder.id}`, { method: 'DELETE' });
		} catch (caught) {
			if (caught instanceof ApiError && caught.status === 409) {
				if (!confirm('This folder is not empty. Delete the folder and everything inside it?'))
					return;
				await api(`/folders/${folder.id}?recursive=true`, { method: 'DELETE' });
			} else {
				toasts.error(errorMessage(caught));
				return;
			}
		}
		if (currentFolder === folder.id) currentFolder = null;
		await load();
		await refreshCounts();
		toasts.success('Folder deleted.');
	}

	async function deleteDocument(document: DocumentItem): Promise<void> {
		if (!confirm(`Delete “${document.name}”? The version history stays on the server.`)) return;
		try {
			await api(`/documents/${document.id}`, { method: 'DELETE' });
			await load();
			await refreshCounts();
			toasts.success('File deleted.');
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function moveDocument(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!moveTarget) return;
		moveBusy = true;
		try {
			await api(`/documents/${moveTarget.id}`, {
				method: 'PATCH',
				body: { folder_id: moveFolder === 'root' ? null : moveFolder }
			});
			moveOpen = false;
			await load();
			toasts.success('File moved.');
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			moveBusy = false;
		}
	}

	async function openVersions(document: DocumentItem): Promise<void> {
		versionsTarget = document;
		versionsOpen = true;
		versionsLoading = true;
		versions = [];
		try {
			const payload = await api<{ versions: DocumentVersion[] }>(
				`/documents/${document.id}/versions`
			);
			versions = payload.versions;
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			versionsLoading = false;
		}
	}

	function iconFor(kind: string) {
		if (kind === 'image') return FileImage;
		if (kind === 'table' || kind === 'data') return FileSpreadsheet;
		if (kind === 'document') return FileText;
		return File;
	}
</script>

<div class="flex flex-col gap-5">
	<PageHeader
		title="Files"
		description="Browse metadata, organise folders and watch who holds an edit lease."
	>
		<Button variant="outline" href={`/libraries/${library?.id}/threads`}>Discuss in Threads</Button>
	</PageHeader>

	<Alert.Root>
		<UploadCloud />
		<Alert.Title>File contents stay with SPICE GUI</Alert.Title>
		<Alert.Description>
			This browser manages names, folders and leases only. Open the desktop application to preview,
			upload or edit a file; it authenticates with an API token.
		</Alert.Description>
	</Alert.Root>

	<div class="grid gap-5 lg:grid-cols-[17rem_1fr]">
		<aside class="flex flex-col gap-2">
			<div class="flex items-center justify-between">
				<h2 class="text-xs font-semibold tracking-widest text-muted-foreground uppercase">
					Folders
				</h2>
				{#if canEdit}
					<Button
						variant="ghost"
						size="icon-sm"
						aria-label="New folder"
						onclick={() => openNameDialog({ kind: 'folder', name: '', parentId: currentFolder })}
					>
						<FolderPlus />
					</Button>
				{/if}
			</div>
			<div class="border">
				<button
					type="button"
					class="flex w-full items-center gap-2 px-3 py-2 text-sm {currentFolder === null
						? 'bg-muted font-medium'
						: 'text-muted-foreground hover:bg-muted/50'}"
					onclick={() => openCurrentFolder(null)}
				>
					<FolderIcon class="size-4" />
					All files
				</button>
				{#each folderRows as row (row.folder.id)}
					<div class="group flex items-center border-t">
						<button
							type="button"
							class="flex min-w-0 flex-1 items-center gap-2 py-2 pe-1 text-sm {currentFolder ===
							row.folder.id
								? 'bg-muted font-medium'
								: 'text-muted-foreground hover:bg-muted/50'}"
							style="padding-inline-start: {0.75 + row.depth * 1.1}rem"
							onclick={() => openCurrentFolder(row.folder.id)}
						>
							<FolderIcon class="size-4 shrink-0" />
							<span class="truncate">{row.folder.name}</span>
							<span class="ms-auto pe-2 text-[11px] tabular-nums">
								{row.folder.document_count ?? 0}
							</span>
						</button>
						{#if canEdit}
							<DropdownMenu.Root>
								<DropdownMenu.Trigger>
									{#snippet child({ props })}
										<button
											class="me-1 p-1 text-muted-foreground opacity-0 group-hover:opacity-100 focus:opacity-100"
											aria-label={`Actions for ${row.folder.name}`}
											{...props}
										>
											<MoreHorizontal class="size-4" />
										</button>
									{/snippet}
								</DropdownMenu.Trigger>
								<DropdownMenu.Content align="end">
									<DropdownMenu.Item
										onSelect={() =>
											openNameDialog({
												kind: 'folder',
												id: row.folder.id,
												name: row.folder.name,
												parentId: row.folder.parent_id
											})}
									>
										<Pencil />
										Rename
									</DropdownMenu.Item>
									<DropdownMenu.Separator />
									<DropdownMenu.Item onSelect={() => void deleteFolder(row.folder)}>
										<Trash2 />
										Delete
									</DropdownMenu.Item>
								</DropdownMenu.Content>
							</DropdownMenu.Root>
						{/if}
					</div>
				{/each}
			</div>
		</aside>

		<section class="flex min-w-0 flex-col gap-4">
			<div class="flex flex-col gap-3 md:flex-row md:items-center">
				<div class="flex min-w-0 flex-wrap items-center gap-1 text-sm">
					<button class="hover:underline" onclick={() => openCurrentFolder(null)}>All files</button>
					{#each breadcrumb as folder (folder.id)}
						<ChevronRight class="size-3.5 text-muted-foreground" />
						<button class="truncate hover:underline" onclick={() => openCurrentFolder(folder.id)}>
							{folder.name}
						</button>
					{/each}
				</div>
				<form
					class="flex items-center gap-2 md:ms-auto"
					onsubmit={(event) => {
						event.preventDefault();
						void load();
					}}
				>
					<div class="relative">
						<Search
							class="pointer-events-none absolute start-2 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
						/>
						<Input class="h-9 w-56 ps-8" placeholder="Search names…" bind:value={search} />
					</div>
					<Button type="submit" variant="outline" size="sm">Search</Button>
				</form>
			</div>

			{#if error}
				<div
					class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
				>
					{error}
				</div>
			{/if}

			<div class="overflow-x-auto border">
				<Table.Root>
					<Table.Header>
						<Table.Row>
							<Table.Head>Name</Table.Head>
							<Table.Head>Kind</Table.Head>
							<Table.Head>Size</Table.Head>
							<Table.Head>Version</Table.Head>
							<Table.Head>Updated</Table.Head>
							<Table.Head>Lease</Table.Head>
							<Table.Head class="text-end">Actions</Table.Head>
						</Table.Row>
					</Table.Header>
					<Table.Body>
						{#if loading}
							<Table.Row>
								<Table.Cell colspan={7} class="py-10 text-center">
									<Spinner class="mx-auto" />
								</Table.Cell>
							</Table.Row>
						{:else if documents.length === 0}
							<Table.Row>
								<Table.Cell colspan={7} class="py-12 text-center text-sm text-muted-foreground">
									{search ? 'No files match this search.' : 'No files in this folder.'}
								</Table.Cell>
							</Table.Row>
						{:else}
							{#each documents as document (document.id)}
								{@const Icon = iconFor(document.kind)}
								<Table.Row>
									<Table.Cell>
										<div class="flex min-w-0 items-center gap-2">
											<Icon class="size-4 shrink-0 text-muted-foreground" />
											<span class="truncate font-medium">{document.name}</span>
										</div>
										{#if document.note}<p class="mt-0.5 line-clamp-1 text-xs text-muted-foreground">
												{document.note}
											</p>{/if}
									</Table.Cell>
									<Table.Cell>
										<Badge variant="secondary">{fileKindLabel(document.kind)}</Badge>
									</Table.Cell>
									<Table.Cell class="text-muted-foreground tabular-nums">
										{formatSize(document.size)}
									</Table.Cell>
									<Table.Cell class="text-muted-foreground tabular-nums">
										v{document.version}
									</Table.Cell>
									<Table.Cell class="text-muted-foreground" title={formatDate(document.updated_at)}>
										{relativeTime(document.updated_at)}
									</Table.Cell>
									<Table.Cell>
										{#if document.lock}
											<span
												class="inline-flex items-center gap-1 text-xs text-amber-600 dark:text-amber-400"
												title={`Expires ${formatDate(document.lock.expires_at)}`}
											>
												<Lock class="size-3.5" />
												{document.lock.user?.display_name ?? 'locked'}
											</span>
										{:else}
											<span class="text-xs text-muted-foreground">Free</span>
										{/if}
									</Table.Cell>
									<Table.Cell class="text-end">
										<DropdownMenu.Root>
											<DropdownMenu.Trigger>
												{#snippet child({ props })}
													<Button
														variant="ghost"
														size="icon-sm"
														aria-label={`Actions for ${document.name}`}
														{...props}
													>
														<MoreHorizontal />
													</Button>
												{/snippet}
											</DropdownMenu.Trigger>
											<DropdownMenu.Content align="end">
												<DropdownMenu.Item onSelect={() => void openVersions(document)}>
													<History />
													Version history
												</DropdownMenu.Item>
												{#if canEdit}
													<DropdownMenu.Separator />
													<DropdownMenu.Item
														onSelect={() =>
															openNameDialog({
																kind: 'document',
																id: document.id,
																name: document.name,
																parentId: document.folder_id
															})}
													>
														<Pencil />
														Rename
													</DropdownMenu.Item>
													<DropdownMenu.Item
														onSelect={() => {
															moveTarget = document;
															moveFolder = document.folder_id ?? 'root';
															moveOpen = true;
														}}
													>
														<FolderInput />
														Move
													</DropdownMenu.Item>
													<DropdownMenu.Separator />
													<DropdownMenu.Item onSelect={() => void deleteDocument(document)}>
														<Trash2 />
														Delete
													</DropdownMenu.Item>
												{/if}
											</DropdownMenu.Content>
										</DropdownMenu.Root>
									</Table.Cell>
								</Table.Row>
							{/each}
						{/if}
					</Table.Body>
				</Table.Root>
			</div>
			<p class="text-xs text-muted-foreground">
				Metadata only · showing {documents.length} of {documentTotal} files{search
					? ' matching the search'
					: ''}
			</p>
		</section>
	</div>
</div>

<Dialog.Root bind:open={nameDialogOpen}>
	<Dialog.Content class="sm:max-w-md">
		<form onsubmit={submitName}>
			<Dialog.Header>
				<Dialog.Title>
					{nameTarget?.kind === 'folder'
						? nameTarget?.id
							? 'Rename folder'
							: 'New folder'
						: 'Rename file'}
				</Dialog.Title>
				<Dialog.Description>
					{nameTarget?.kind === 'folder'
						? 'Folder names are visible to every library member.'
						: 'The extension controls the document kind.'}
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if nameError}<p
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{nameError}
					</p>{/if}
				<Field.Field>
					<Field.Label for="name-value">Name</Field.Label>
					<Input id="name-value" required bind:value={nameValue} />
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (nameDialogOpen = false)}>
					Cancel
				</Button>
				<Button type="submit" disabled={nameBusy || !nameValue.trim()}>
					{#if nameBusy}<Spinner />{/if}
					Save
				</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root bind:open={moveOpen}>
	<Dialog.Content class="sm:max-w-md">
		<form onsubmit={moveDocument}>
			<Dialog.Header>
				<Dialog.Title>Move “{moveTarget?.name}”</Dialog.Title>
				<Dialog.Description>Choose a folder in this library.</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				<Field.Field>
					<Field.Label for="move-folder">Folder</Field.Label>
					<select
						id="move-folder"
						class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
						bind:value={moveFolder}
					>
						<option value="root">All files (root)</option>
						{#each folderRows as row (row.folder.id)}
							<option value={row.folder.id}>{'— '.repeat(row.depth)}{row.folder.name}</option>
						{/each}
					</select>
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (moveOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={moveBusy}>
					{#if moveBusy}<Spinner />{/if}
					Move
				</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root bind:open={versionsOpen}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>Version history</Dialog.Title>
			<Dialog.Description>{versionsTarget?.name} · metadata only</Dialog.Description>
		</Dialog.Header>
		<div class="max-h-96 overflow-y-auto py-2">
			{#if versionsLoading}
				<Spinner class="mx-auto my-8" />
			{:else}
				<div class="divide-y border">
					{#each versions as version (version.id)}
						<div class="flex items-center justify-between gap-3 px-3 py-2 text-sm">
							<div>
								<p class="font-medium">v{version.version} · {formatSize(version.size)}</p>
								<p class="text-xs text-muted-foreground">
									{version.created_by_name || 'Unknown'} · {formatDate(version.created_at)}
								</p>
								{#if version.note}<p class="text-xs text-muted-foreground">{version.note}</p>{/if}
							</div>
							<Badge variant="secondary">{version.mime}</Badge>
						</div>
					{/each}
				</div>
			{/if}
		</div>
		<Dialog.Footer>
			<Button variant="outline" onclick={() => (versionsOpen = false)}>Close</Button>
		</Dialog.Footer>
	</Dialog.Content>
</Dialog.Root>
