<script lang="ts">
	import { getContext } from 'svelte';
	import { page } from '$app/state';
	import { api, ApiError, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { formatDateShort, initials, relativeTime } from '#lib/format.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { Board, BoardColumn, BriefUser, Comment, Task } from '#lib/api/types.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import * as DropdownMenu from '#lib/components/ui/dropdown-menu/index.js';
	import {
		ArrowLeft,
		CalendarDays,
		CheckSquare,
		GripVertical,
		MessageSquare,
		MoreHorizontal,
		Plus,
		Settings2,
		Trash2,
		X
	} from '@lucide/svelte';

	const libraryState = getContext<LibraryState>(LIBRARY_CONTEXT);
	const library = $derived(libraryState.library);

	let board = $state<Board | null>(null);
	let tasks = $state<Task[]>([]);
	let role = $state('viewer');
	let members = $state<BriefUser[]>([]);
	let loading = $state(true);
	let error = $state('');
	let draggingId = $state<string | null>(null);
	let dropColumn = $state<string | null>(null);

	const canEdit = $derived(role === 'owner' || role === 'editor' || auth.user?.role === 'admin');
	const canDeleteBoard = $derived(role === 'owner' || auth.user?.role === 'admin');

	let taskOpen = $state(false);
	let editing = $state<Task | null>(null);
	let taskColumn = $state('backlog');
	let title = $state('');
	let description = $state('');
	let priority = $state<Task['priority']>('normal');
	let assigneeId = $state('');
	let startDate = $state('');
	let dueDate = $state('');
	let labelsText = $state('');
	let taskBusy = $state(false);
	let taskError = $state('');
	let comments = $state<Comment[]>([]);
	let commentsLoading = $state(false);
	let commentBody = $state('');
	let commentBusy = $state(false);

	let settingsOpen = $state(false);
	let settingsName = $state('');
	let settingsSwimlane = $state('none');
	let settingsColumns = $state<BoardColumn[]>([]);
	let settingsBusy = $state(false);
	let settingsError = $state('');

	const columns = $derived(board?.columns ?? []);

	function tasksIn(columnId: string): Task[] {
		return tasks
			.filter((task) => task.column_id === columnId)
			.sort((a, b) => a.position - b.position);
	}

	async function load(): Promise<void> {
		const boardId = page.params.boardId ?? '';
		if (!boardId) return;
		loading = true;
		error = '';
		try {
			const payload = await api<{ board: Board; tasks: Task[]; role: string }>(
				`/boards/${boardId}`
			);
			board = payload.board;
			tasks = payload.tasks;
			role = payload.role;
			if (library) {
				const memberPayload = await api<{ members: { user: BriefUser }[] }>(
					`/libraries/${library.id}/members`
				);
				members = memberPayload.members.map((member) => member.user);
			}
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		const id = page.params.boardId;
		if (id) void load();
	});

	function resetTaskForm(): void {
		title = '';
		description = '';
		priority = 'normal';
		assigneeId = '';
		startDate = '';
		dueDate = '';
		labelsText = '';
		taskError = '';
		comments = [];
		commentBody = '';
	}

	function openCreate(columnId: string): void {
		editing = null;
		taskColumn = columnId;
		resetTaskForm();
		taskOpen = true;
	}

	async function openTask(task: Task): Promise<void> {
		editing = task;
		taskColumn = task.column_id;
		title = task.title;
		description = task.description;
		priority = task.priority;
		assigneeId = task.assignee?.id ?? '';
		startDate = task.start_date ?? '';
		dueDate = task.due_date ?? '';
		labelsText = task.labels.join(', ');
		taskError = '';
		commentBody = '';
		taskOpen = true;
		commentsLoading = true;
		comments = [];
		try {
			const payload = await api<{ comments: Comment[] }>(`/tasks/${task.id}/comments`);
			comments = payload.comments;
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			commentsLoading = false;
		}
	}

	async function saveTask(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!board) return;
		taskBusy = true;
		taskError = '';
		const body = {
			title: title.trim(),
			description,
			priority,
			labels: labelsText
				.split(',')
				.map((label) => label.trim())
				.filter(Boolean),
			assignee_id: assigneeId || null,
			start_date: startDate || null,
			due_date: dueDate || null
		};
		try {
			if (editing) {
				await api(`/tasks/${editing.id}`, { method: 'PATCH', body: { ...body, rev: editing.rev } });
			} else {
				await api(`/boards/${board.id}/tasks`, {
					method: 'POST',
					body: { ...body, column_id: taskColumn }
				});
			}
			taskOpen = false;
			await load();
			await libraryState.reload();
		} catch (caught) {
			taskError =
				caught instanceof ApiError && caught.status === 409
					? 'Someone else changed this task. Close the dialog and try again.'
					: errorMessage(caught);
		} finally {
			taskBusy = false;
		}
	}

	async function moveTask(task: Task, columnId: string, force = false): Promise<void> {
		if (!board || task.column_id === columnId) return;
		try {
			await api(`/tasks/${task.id}/move`, {
				method: 'POST',
				body: { rev: task.rev, column_id: columnId, force }
			});
			await load();
		} catch (caught) {
			if (caught instanceof ApiError && caught.status === 409) {
				const detail = caught.detail as { message?: string } | null;
				if (detail?.message?.includes('WIP')) {
					if (confirm('This column is at its WIP limit. Move the task anyway?')) {
						await moveTask(task, columnId, true);
					}
					return;
				}
				toasts.error('The task changed elsewhere. Reloading the board.');
				await load();
				return;
			}
			toasts.error(errorMessage(caught));
		}
	}

	async function deleteTask(): Promise<void> {
		if (!editing || !confirm(`Delete “${editing.title}”?`)) return;
		try {
			await api(`/tasks/${editing.id}`, { method: 'DELETE' });
			taskOpen = false;
			await load();
			await libraryState.reload();
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	async function addComment(): Promise<void> {
		if (!editing || !commentBody.trim()) return;
		commentBusy = true;
		try {
			const payload = await api<{ comment: Comment }>(`/tasks/${editing.id}/comments`, {
				method: 'POST',
				body: { body: commentBody.trim() }
			});
			comments = [...comments, payload.comment];
			commentBody = '';
		} catch (caught) {
			toasts.error(errorMessage(caught));
		} finally {
			commentBusy = false;
		}
	}

	function openSettings(): void {
		if (!board) return;
		settingsName = board.name;
		settingsSwimlane = board.swimlane;
		settingsColumns = structuredClone(board.columns);
		settingsError = '';
		settingsOpen = true;
	}

	function addColumn(): void {
		const number = settingsColumns.length + 1;
		settingsColumns = [
			...settingsColumns,
			{
				id: `column-${Date.now().toString(36)}-${number}`,
				name: `Column ${number}`,
				color: '#64748b',
				wip_limit: null,
				dod: '',
				done: false
			}
		];
	}

	async function saveSettings(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!board) return;
		settingsBusy = true;
		settingsError = '';
		try {
			await api(`/boards/${board.id}`, {
				method: 'PATCH',
				body: {
					name: settingsName.trim(),
					swimlane: settingsSwimlane,
					columns: settingsColumns.map((column) => ({
						...column,
						name: column.name.trim(),
						wip_limit: column.wip_limit ?? null
					}))
				}
			});
			settingsOpen = false;
			await load();
		} catch (caught) {
			settingsError = errorMessage(caught);
		} finally {
			settingsBusy = false;
		}
	}

	async function deleteBoard(): Promise<void> {
		if (!board || !confirm(`Delete board “${board.name}” and all of its tasks?`)) return;
		try {
			await api(`/boards/${board.id}`, { method: 'DELETE' });
			await libraryState.reload();
			location.href = `/libraries/${library?.id}/boards`;
		} catch (caught) {
			toasts.error(errorMessage(caught));
		}
	}

	function priorityClass(value: Task['priority']): string {
		if (value === 'urgent') return 'border-red-500/50 text-red-700 dark:text-red-400';
		if (value === 'high') return 'border-amber-500/50 text-amber-700 dark:text-amber-400';
		if (value === 'low') return 'border-slate-400/50 text-muted-foreground';
		return 'border-border text-muted-foreground';
	}

	function isOverdue(task: Task): boolean {
		return (
			!!task.due_date && !task.completed_at && task.due_date < new Date().toISOString().slice(0, 10)
		);
	}
</script>

<div class="flex flex-col gap-5">
	<a
		href={`/libraries/${library?.id}/boards`}
		class="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
	>
		<ArrowLeft class="size-4" /> Back to boards
	</a>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{:else if loading && !board}
		<div class="grid place-items-center border py-24"><Spinner /></div>
	{:else if board}
		<header class="flex flex-wrap items-end justify-between gap-3">
			<div>
				<h1 class="text-2xl font-semibold tracking-tight">{board.name}</h1>
				<p class="mt-1 text-sm text-muted-foreground">
					{tasks.length} tasks · swimlane {board.swimlane} · updated {relativeTime(
						board.updated_at
					)}
				</p>
			</div>
			<div class="flex items-center gap-2">
				{#if canEdit}
					<Button size="sm" onclick={() => openCreate(columns[0]?.id ?? 'backlog')}>
						<Plus /> New task
					</Button>
				{/if}
				{#if canEdit}
					<Button
						variant="outline"
						size="icon-sm"
						aria-label="Board settings"
						onclick={openSettings}
					>
						<Settings2 />
					</Button>
				{/if}
				{#if canDeleteBoard}
					<DropdownMenu.Root>
						<DropdownMenu.Trigger>
							{#snippet child({ props })}
								<Button variant="ghost" size="icon-sm" aria-label="More board actions" {...props}>
									<MoreHorizontal />
								</Button>
							{/snippet}
						</DropdownMenu.Trigger>
						<DropdownMenu.Content align="end">
							<DropdownMenu.Item onSelect={() => void deleteBoard()}>
								<Trash2 /> Delete board
							</DropdownMenu.Item>
						</DropdownMenu.Content>
					</DropdownMenu.Root>
				{/if}
			</div>
		</header>

		<div class="-mx-1 flex gap-3 overflow-x-auto pb-4">
			{#each columns as column (column.id)}
				{@const columnTasks = tasksIn(column.id)}
				<section
					role="list"
					aria-label={column.name}
					class="flex w-72 shrink-0 flex-col border {dropColumn === column.id
						? 'bg-muted/60'
						: 'bg-muted/20'}"
					ondragover={(event) => {
						if (!canEdit || !draggingId) return;
						event.preventDefault();
						dropColumn = column.id;
					}}
					ondragleave={() => {
						if (dropColumn === column.id) dropColumn = null;
					}}
					ondrop={(event) => {
						event.preventDefault();
						dropColumn = null;
						const task = tasks.find((item) => item.id === draggingId);
						draggingId = null;
						if (task) void moveTask(task, column.id);
					}}
				>
					<header class="flex items-center gap-2 border-b px-3 py-2">
						<span class="size-2" style="background: {column.color}"></span>
						<h2 class="text-xs font-semibold tracking-widest uppercase">{column.name}</h2>
						<span class="text-xs text-muted-foreground tabular-nums">
							{columnTasks.length}{column.wip_limit ? ` / ${column.wip_limit}` : ''}
						</span>
						{#if column.done}<Badge variant="secondary" class="ms-auto text-[10px]">
								Done
							</Badge>{/if}
					</header>
					{#if column.dod}
						<p class="border-b px-3 py-1.5 text-[11px] leading-snug text-muted-foreground">
							{column.dod}
						</p>
					{/if}
					<div class="flex min-h-24 flex-1 flex-col gap-2 p-2">
						{#each columnTasks as task (task.id)}
							<article
								class="group border bg-background p-3 shadow-xs transition-colors hover:border-foreground/30"
								draggable={canEdit}
								ondragstart={(event) => {
									draggingId = task.id;
									event.dataTransfer?.setData('text/plain', task.id);
									if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
								}}
								ondragend={() => {
									draggingId = null;
									dropColumn = null;
								}}
							>
								<button type="button" class="w-full text-start" onclick={() => void openTask(task)}>
									<div class="flex items-start gap-1.5">
										{#if canEdit}<GripVertical
												class="mt-0.5 size-3.5 shrink-0 text-muted-foreground/50"
											/>{/if}
										<p class="min-w-0 flex-1 text-sm leading-snug font-medium">{task.title}</p>
									</div>
									{#if task.labels.length > 0}
										<div class="mt-2 flex flex-wrap gap-1">
											{#each task.labels as label (label)}
												<span class="border px-1.5 py-0.5 text-[10px] text-muted-foreground">
													{label}
												</span>
											{/each}
										</div>
									{/if}
									<div
										class="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-muted-foreground"
									>
										<span
											class="inline-flex items-center gap-1 border px-1 py-0.5 {priorityClass(
												task.priority
											)}"
										>
											{task.priority}
										</span>
										{#if task.due_date}
											<span
												class="inline-flex items-center gap-1 {isOverdue(task)
													? 'text-destructive'
													: ''}"
											>
												<CalendarDays class="size-3" />{formatDateShort(task.due_date)}
											</span>
										{/if}
										{#if task.checklist.length > 0}
											<span class="inline-flex items-center gap-1">
												<CheckSquare class="size-3" />{task.checklist.filter((item) => item.done)
													.length}/{task.checklist.length}
											</span>
										{/if}
										{#if task.comment_count > 0}
											<span class="inline-flex items-center gap-1">
												<MessageSquare class="size-3" />{task.comment_count}
											</span>
										{/if}
										{#if task.assignee}
											<span
												class="ms-auto grid size-5 place-items-center rounded-full bg-muted text-[9px] font-semibold"
												title={task.assignee.display_name}
											>
												{initials(task.assignee.display_name)}
											</span>
										{/if}
									</div>
								</button>
							</article>
						{/each}
						{#if canEdit}
							<button
								type="button"
								class="flex items-center justify-center gap-1 border border-dashed py-2 text-xs text-muted-foreground hover:border-foreground/30 hover:text-foreground"
								onclick={() => openCreate(column.id)}
							>
								<Plus class="size-3.5" /> Add task
							</button>
						{/if}
					</div>
				</section>
			{/each}
		</div>
	{/if}
</div>

<Dialog.Root bind:open={taskOpen}>
	<Dialog.Content class="max-h-[92vh] overflow-y-auto sm:max-w-2xl">
		<form onsubmit={saveTask}>
			<Dialog.Header>
				<Dialog.Title>{editing ? 'Edit task' : 'New task'}</Dialog.Title>
				<Dialog.Description>
					{editing
						? `Revision ${editing.rev} · created by ${editing.created_by_name || 'unknown'}`
						: 'The task starts in the selected column.'}
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if taskError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{taskError}
					</div>
				{/if}
				<Field.Field>
					<Field.Label for="task-title">Title</Field.Label>
					<Input id="task-title" required maxlength={240} bind:value={title} disabled={!canEdit} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="task-description">Description</Field.Label>
					<Textarea id="task-description" rows={4} bind:value={description} disabled={!canEdit} />
				</Field.Field>
				<div class="grid gap-4 sm:grid-cols-2">
					<Field.Field>
						<Field.Label for="task-column">Column</Field.Label>
						<select
							id="task-column"
							class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
							bind:value={taskColumn}
							disabled={!editing}
						>
							{#each columns as column (column.id)}<option value={column.id}>
									{column.name}
								</option>{/each}
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="task-priority">Priority</Field.Label>
						<select
							id="task-priority"
							class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
							bind:value={priority}
							disabled={!canEdit}
						>
							<option value="low">Low</option>
							<option value="normal">Normal</option>
							<option value="high">High</option>
							<option value="urgent">Urgent</option>
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="task-assignee">Assignee</Field.Label>
						<select
							id="task-assignee"
							class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
							bind:value={assigneeId}
							disabled={!canEdit}
						>
							<option value="">Unassigned</option>
							{#each members as member (member.id)}<option value={member.id}>
									{member.display_name}
								</option>{/each}
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="task-labels">Labels</Field.Label>
						<Input
							id="task-labels"
							placeholder="comma, separated"
							bind:value={labelsText}
							disabled={!canEdit}
						/>
					</Field.Field>
					<Field.Field>
						<Field.Label for="task-start">Start</Field.Label>
						<Input id="task-start" type="date" bind:value={startDate} disabled={!canEdit} />
					</Field.Field>
					<Field.Field>
						<Field.Label for="task-due">Due</Field.Label>
						<Input id="task-due" type="date" bind:value={dueDate} disabled={!canEdit} />
					</Field.Field>
				</div>
				{#if editing && editing.checklist.length > 0}
					<div class="border p-3">
						<p class="mb-2 text-xs font-semibold tracking-widest text-muted-foreground uppercase">
							Checklist
						</p>
						<ul class="grid gap-1 text-sm">
							{#each editing.checklist as item (item.id)}
								<li
									class="flex items-center gap-2 {item.done
										? 'text-muted-foreground line-through'
										: ''}"
								>
									<CheckSquare class="size-3.5" />{item.text}
								</li>
							{/each}
						</ul>
					</div>
				{/if}
				{#if editing}
					<div class="border p-3">
						<p
							class="mb-2 flex items-center gap-2 text-xs font-semibold tracking-widest text-muted-foreground uppercase"
						>
							<MessageSquare class="size-3.5" /> Comments
						</p>
						{#if commentsLoading}
							<Spinner class="my-3" />
						{:else}
							<div class="divide-y">
								{#each comments as comment (comment.id)}
									<div class="py-2 text-sm">
										<p class="text-[11px] text-muted-foreground">
											{comment.author.display_name} · {relativeTime(comment.created_at)}
										</p>
										<p class="mt-0.5 whitespace-pre-wrap">{comment.body}</p>
									</div>
								{:else}
									<p class="py-2 text-sm text-muted-foreground">No comments yet.</p>
								{/each}
							</div>
							{#if canEdit}
								<div class="mt-2 flex gap-2">
									<Input
										placeholder="Add a comment…"
										bind:value={commentBody}
										onkeydown={(event: KeyboardEvent) => {
											if (event.key === 'Enter') {
												event.preventDefault();
												void addComment();
											}
										}}
									/>
									<Button
										type="button"
										size="sm"
										disabled={commentBusy || !commentBody.trim()}
										onclick={() => void addComment()}
									>
										Add
									</Button>
								</div>
							{/if}
						{/if}
					</div>
				{/if}
			</div>
			<Dialog.Footer class="flex-wrap">
				{#if editing && canEdit}
					<Button type="button" variant="destructive" size="sm" onclick={() => void deleteTask()}>
						<Trash2 /> Delete
					</Button>
				{/if}
				<div class="ms-auto flex gap-2">
					<Button type="button" variant="outline" onclick={() => (taskOpen = false)}>Close</Button>
					{#if canEdit}
						<Button type="submit" disabled={taskBusy || !title.trim()}>
							{#if taskBusy}<Spinner />{/if}
							Save
						</Button>
					{/if}
				</div>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>

<Dialog.Root bind:open={settingsOpen}>
	<Dialog.Content class="max-h-[92vh] overflow-y-auto sm:max-w-2xl">
		<form onsubmit={saveSettings}>
			<Dialog.Header>
				<Dialog.Title>Board settings</Dialog.Title>
				<Dialog.Description>
					Columns can be renamed, limited or removed while empty. At least one column must be marked
					done.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if settingsError}
					<div
						class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
					>
						{settingsError}
					</div>
				{/if}
				<div class="grid gap-4 sm:grid-cols-2">
					<Field.Field>
						<Field.Label for="settings-name">Name</Field.Label>
						<Input id="settings-name" required bind:value={settingsName} />
					</Field.Field>
					<Field.Field>
						<Field.Label for="settings-swimlane">Swimlanes</Field.Label>
						<select
							id="settings-swimlane"
							class="h-10 border border-input bg-transparent px-2 py-0 text-sm"
							bind:value={settingsSwimlane}
						>
							<option value="none">None</option>
							<option value="priority">By priority</option>
							<option value="assignee">By assignee</option>
						</select>
					</Field.Field>
				</div>
				<div class="grid gap-2">
					<div class="flex items-center justify-between">
						<p class="text-xs font-semibold tracking-widest text-muted-foreground uppercase">
							Columns
						</p>
						<Button type="button" variant="outline" size="sm" onclick={addColumn}>
							<Plus /> Add column
						</Button>
					</div>
					{#each settingsColumns as column, index (column.id)}
						<div
							class="grid gap-2 border p-2 sm:grid-cols-[1fr_4rem_1fr_auto_auto] sm:items-center"
						>
							<Input bind:value={column.name} aria-label="Column name" />
							<Input
								type="number"
								min={1}
								max={999}
								placeholder="WIP"
								bind:value={column.wip_limit}
								aria-label="WIP limit"
							/>
							<Input
								bind:value={column.dod}
								placeholder="Definition of done"
								aria-label="Definition of done"
							/>
							<label class="flex items-center gap-1 text-xs">
								<input type="checkbox" bind:checked={column.done} /> Done
							</label>
							<Button
								type="button"
								variant="ghost"
								size="icon-sm"
								aria-label="Remove column"
								disabled={settingsColumns.length <= 1}
								onclick={() => (settingsColumns = settingsColumns.filter((_, i) => i !== index))}
							>
								<X />
							</Button>
						</div>
					{/each}
				</div>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (settingsOpen = false)}>
					Cancel
				</Button>
				<Button type="submit" disabled={settingsBusy}>Save</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
