<script lang="ts">
	import { getContext } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { formatDate, formatSize, relativeTime } from '#lib/format.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { Post, Thread } from '#lib/api/types.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as DropdownMenu from '#lib/components/ui/dropdown-menu/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import {
		ArrowLeft,
		CheckCircle2,
		CornerDownRight,
		Lock,
		LockOpen,
		MessageSquare,
		MoreHorizontal,
		Paperclip,
		Pin,
		PinOff,
		Send,
		Trash2
	} from '@lucide/svelte';

	const libraryState = getContext<LibraryState>(LIBRARY_CONTEXT);
	const library = $derived(libraryState.library);

	let thread = $state<Thread | null>(null);
	let posts = $state<Post[]>([]);
	let role = $state('viewer');
	let loading = $state(true);
	let error = $state('');

	let reply = $state('');
	let replyTo = $state<Post | null>(null);
	let posting = $state(false);
	let postError = $state('');

	let editOpen = $state(false);
	let editTarget = $state<Post | null>(null);
	let editBody = $state('');
	let editBusy = $state(false);

	const canModerate = $derived(
		role === 'owner' || role === 'editor' || auth.user?.role === 'admin'
	);
	const canPost = $derived(!!thread && !thread.locked);

	const activePosts = $derived(posts.filter((post) => !post.deleted));
	const roots = $derived(
		activePosts.filter(
			(post) => !post.parent_id || !activePosts.some((item) => item.id === post.parent_id)
		)
	);

	function depthOf(post: Post): number {
		let depth = 0;
		let cursor = post.parent_id;
		const seen: string[] = [];
		while (cursor && !seen.includes(cursor)) {
			seen.push(cursor);
			const parent = activePosts.find((item) => item.id === cursor);
			if (!parent) break;
			depth += 1;
			cursor = parent.parent_id;
		}
		return Math.min(depth, 3);
	}

	function descendantsOf(rootId: string): Post[] {
		const result: Post[] = [];
		const walk = (parentId: string) => {
			for (const post of activePosts.filter((item) => item.parent_id === parentId)) {
				result.push(post);
				walk(post.id);
			}
		};
		walk(rootId);
		return result;
	}

	async function load(): Promise<void> {
		const threadId = page.params.threadId ?? '';
		if (!threadId) return;
		loading = true;
		error = '';
		try {
			const payload = await api<{ thread: Thread; posts: Post[]; role: string }>(
				`/threads/${threadId}`
			);
			thread = payload.thread;
			posts = payload.posts;
			role = payload.role;
			await api(`/threads/${threadId}/read`, { method: 'POST' }).catch(() => undefined);
			await libraryState.reload();
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		const id = page.params.threadId;
		if (id) void load();
	});

	async function submitReply(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!thread || !reply.trim()) return;
		posting = true;
		postError = '';
		try {
			await api(`/threads/${thread.id}/posts`, {
				method: 'POST',
				body: { body_md: reply.trim(), parent_id: replyTo?.id ?? null }
			});
			reply = '';
			replyTo = null;
			await load();
		} catch (caught) {
			postError = errorMessage(caught);
		} finally {
			posting = false;
		}
	}

	async function moderate(patch: Record<string, boolean>): Promise<void> {
		if (!thread) return;
		try {
			const payload = await api<{ thread: Thread }>(`/threads/${thread.id}`, {
				method: 'PATCH',
				body: patch
			});
			thread = payload.thread;
			await libraryState.reload();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function deleteThread(): Promise<void> {
		if (!thread || !confirm(`Delete “${thread.title}” and its replies?`)) return;
		try {
			await api(`/threads/${thread.id}`, { method: 'DELETE' });
			await libraryState.reload();
			await goto(`/libraries/${library?.id}/threads`);
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	function openEdit(post: Post): void {
		editTarget = post;
		editBody = post.body_md;
		editOpen = true;
	}

	async function saveEdit(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!editTarget) return;
		editBusy = true;
		try {
			await api(`/posts/${editTarget.id}`, { method: 'PATCH', body: { body_md: editBody } });
			editOpen = false;
			await load();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			editBusy = false;
		}
	}

	async function deletePost(post: Post): Promise<void> {
		if (!confirm('Delete this reply?')) return;
		try {
			await api(`/posts/${post.id}`, { method: 'DELETE' });
			await load();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}
</script>

<div class="flex flex-col gap-5">
	<a
		href={`/libraries/${library?.id}/threads`}
		class="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
	>
		<ArrowLeft class="size-4" /> Back to threads
	</a>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{:else if loading && !thread}
		<div class="grid place-items-center border py-24"><Spinner /></div>
	{:else if thread}
		<header class="flex flex-col gap-3 border p-5">
			<div class="flex flex-wrap items-start gap-2">
				{#if thread.pinned}<Pin class="mt-1 size-4 text-muted-foreground" />{/if}
				{#if thread.solved}<CheckCircle2 class="mt-1 size-4 text-emerald-600" />{/if}
				<h1 class="min-w-0 flex-1 text-xl font-semibold tracking-tight">{thread.title}</h1>
				{#if canModerate}
					<DropdownMenu.Root>
						<DropdownMenu.Trigger>
							{#snippet child({ props })}
								<Button variant="ghost" size="icon-sm" aria-label="Thread actions" {...props}>
									<MoreHorizontal />
								</Button>
							{/snippet}
						</DropdownMenu.Trigger>
						<DropdownMenu.Content align="end">
							<DropdownMenu.Item onSelect={() => void moderate({ pinned: !thread?.pinned })}>
								{#if thread.pinned}<PinOff />{/if}
								{thread.pinned ? 'Unpin' : 'Pin'}
							</DropdownMenu.Item>
							<DropdownMenu.Item onSelect={() => void moderate({ locked: !thread?.locked })}>
								{#if thread.locked}<LockOpen />{/if}
								{thread.locked ? 'Unlock' : 'Lock'}
							</DropdownMenu.Item>
							<DropdownMenu.Item onSelect={() => void moderate({ solved: !thread?.solved })}>
								<CheckCircle2 />
								{thread.solved ? 'Mark unsolved' : 'Mark solved'}
							</DropdownMenu.Item>
							<DropdownMenu.Separator />
							<DropdownMenu.Item onSelect={() => void deleteThread()}>
								<Trash2 />
								Delete thread
							</DropdownMenu.Item>
						</DropdownMenu.Content>
					</DropdownMenu.Root>
				{/if}
			</div>
			<div class="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
				{#if thread.category_name}<Badge variant="secondary">{thread.category_name}</Badge>{/if}
				{#if thread.locked}<Badge variant="outline"><Lock class="size-3" /> Locked</Badge>{/if}
				{#if thread.solved}<Badge variant="outline">Solved</Badge>{/if}
				<span>{thread.author.display_name}</span>
				<span>opened {relativeTime(thread.created_at)}</span>
				<span class="inline-flex items-center gap-1">
					<MessageSquare class="size-3" />{thread.post_count} posts
				</span>
			</div>
		</header>

		<div class="flex flex-col gap-4">
			{#each roots as post (post.id)}
				{@render postCard(post, 0)}
				{#each descendantsOf(post.id) as child (child.id)}
					{@render postCard(child, depthOf(child))}
				{/each}
			{/each}
		</div>

		{#snippet postCard(post: Post, depth: number)}
			<article class="border" style="margin-inline-start: {depth * 1.25}rem">
				<div class="flex items-center justify-between gap-2 border-b bg-muted/30 px-4 py-2">
					<div class="flex min-w-0 flex-wrap items-center gap-2 text-xs text-muted-foreground">
						<span class="font-medium text-foreground">{post.author.display_name}</span>
						<span title={formatDate(post.created_at)}>{relativeTime(post.created_at)}</span>
						{#if post.edited_at}<span>edited {relativeTime(post.edited_at)}</span>{/if}
						{#if depth > 0}<CornerDownRight class="size-3" />{/if}
					</div>
					<DropdownMenu.Root>
						<DropdownMenu.Trigger>
							{#snippet child({ props })}
								<Button variant="ghost" size="icon-xs" aria-label="Post actions" {...props}>
									<MoreHorizontal />
								</Button>
							{/snippet}
						</DropdownMenu.Trigger>
						<DropdownMenu.Content align="end">
							{#if !thread?.locked}
								<DropdownMenu.Item
									onSelect={() => {
										replyTo = post;
									}}
								>
									Reply
								</DropdownMenu.Item>
							{/if}
							{#if post.author.id === auth.user?.id || canModerate}
								<DropdownMenu.Item onSelect={() => openEdit(post)}>Edit</DropdownMenu.Item>
								<DropdownMenu.Separator />
								<DropdownMenu.Item onSelect={() => void deletePost(post)}>
									<Trash2 /> Delete
								</DropdownMenu.Item>
							{/if}
						</DropdownMenu.Content>
					</DropdownMenu.Root>
				</div>
				<div class="px-4 py-4 text-sm leading-relaxed whitespace-pre-wrap">{post.body_md}</div>
				{#if post.attachments.length > 0}
					<div class="flex flex-wrap gap-2 border-t px-4 py-2">
						{#each post.attachments as attachment (attachment.id)}
							<span
								class="inline-flex items-center gap-1 border px-2 py-1 text-xs text-muted-foreground"
							>
								<Paperclip class="size-3" />
								{attachment.name}
								<span class="opacity-60">
									v{attachment.version} · {formatSize(attachment.size)}
								</span>
							</span>
						{/each}
					</div>
				{/if}
			</article>
		{/snippet}

		<section class="border p-4">
			{#if thread.locked}
				<p class="flex items-center gap-2 text-sm text-muted-foreground">
					<Lock class="size-4" /> This thread is locked. A library editor can unlock it.
				</p>
			{:else}
				<form onsubmit={submitReply} class="flex flex-col gap-3">
					{#if replyTo}
						<div
							class="flex items-center justify-between gap-2 bg-muted/50 px-3 py-2 text-xs text-muted-foreground"
						>
							<span>Replying to {replyTo.author.display_name}</span>
							<button type="button" class="hover:text-foreground" onclick={() => (replyTo = null)}>
								Cancel
							</button>
						</div>
					{/if}
					{#if postError}
						<div
							class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
						>
							{postError}
						</div>
					{/if}
					<Textarea rows={4} placeholder="Write a reply…" bind:value={reply} disabled={!canPost} />
					<div class="flex justify-end">
						<Button type="submit" disabled={posting || !reply.trim()}>
							{#if posting}<Spinner />{:else}<Send />{/if}
							Post reply
						</Button>
					</div>
				</form>
			{/if}
		</section>
	{/if}
</div>

<Dialog.Root bind:open={editOpen}>
	<Dialog.Content class="sm:max-w-xl">
		<form onsubmit={saveEdit}>
			<Dialog.Header>
				<Dialog.Title>Edit post</Dialog.Title>
				<Dialog.Description>
					Keep the discussion readable; edits are marked with a timestamp.
				</Dialog.Description>
			</Dialog.Header>
			<div class="py-4">
				<Field.Field>
					<Field.Label for="edit-body">Body</Field.Label>
					<Textarea id="edit-body" rows={10} bind:value={editBody} />
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (editOpen = false)}>Cancel</Button>
				<Button type="submit" disabled={editBusy || !editBody.trim()}>Save</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
