<script lang="ts">
	import { getContext } from 'svelte';
	import { api, errorMessage } from '#lib/api/client.js';
	import { auth } from '#lib/auth.svelte.js';
	import { toasts } from '#lib/toast.svelte.js';
	import { LIBRARY_CONTEXT, type LibraryState } from '#lib/library-context.js';
	import type { InventoryItem, InventoryKind, InventoryQc, InventoryStatus } from '#lib/api/types.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Dialog from '#lib/components/ui/dialog/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import PageHeader from '#lib/components/page-header.svelte';
	import EmptyState from '#lib/components/empty-state.svelte';
	import { Boxes, Pencil, Plus, Search, Trash2 } from '@lucide/svelte';

	const libraryState = getContext<LibraryState>(LIBRARY_CONTEXT);
	const library = $derived(libraryState.library);
	const canEdit = $derived(
		library?.role === 'owner' || library?.role === 'editor' || auth.user?.role === 'admin'
	);

	const KINDS: InventoryKind[] = ['strain', 'plasmid', 'primer', 'reagent', 'sample'];
	const STATUSES: InventoryStatus[] = ['available', 'low', 'depleted', 'quarantine', 'archived'];
	const QC: InventoryQc[] = ['untested', 'passed', 'failed'];

	const KIND_LABEL: Record<InventoryKind, string> = {
		strain: 'Strain',
		plasmid: 'Plasmid',
		primer: 'Primer',
		reagent: 'Reagent',
		sample: 'Sample'
	};
	const STATUS_LABEL: Record<InventoryStatus, string> = {
		available: 'Available',
		low: 'Low',
		depleted: 'Depleted',
		quarantine: 'Quarantine',
		archived: 'Archived'
	};
	const QC_LABEL: Record<InventoryQc, string> = {
		untested: 'Untested',
		passed: 'Passed',
		failed: 'Failed'
	};

	let items = $state<InventoryItem[]>([]);
	let loading = $state(true);
	let error = $state('');
	let search = $state('');
	let kindFilter = $state('');
	let statusFilter = $state('');

	let open = $state(false);
	let editing = $state<InventoryItem | null>(null);
	let busy = $state(false);
	let formError = $state('');

	let kind = $state<InventoryKind>('strain');
	let name = $state('');
	let alias = $state('');
	let description = $state('');
	let organism = $state('');
	let genotype = $state('');
	let sequence = $state('');
	let concentration = $state('');
	let concentrationUnit = $state('ng/µL');
	let quantity = $state('0');
	let quantityUnit = $state('vials');
	let freezer = $state('');
	let rack = $state('');
	let box = $state('');
	let position = $state('');
	let status = $state<InventoryStatus>('available');
	let qc = $state<InventoryQc>('untested');
	let tags = $state('');

	const filtered = $derived.by(() => {
		const needle = search.trim().toLowerCase();
		return items.filter((item) => {
			if (kindFilter && item.kind !== kindFilter) return false;
			if (statusFilter && item.status !== statusFilter) return false;
			if (!needle) return true;
			const haystack = [item.name, item.alias, item.description, ...item.tags]
				.join(' ')
				.toLowerCase();
			return haystack.includes(needle);
		});
	});
	const lowCount = $derived(items.filter((item) => item.status === 'low' || item.status === 'depleted').length);
	const qcCount = $derived(items.filter((item) => item.qc === 'passed').length);
	const quarantineCount = $derived(items.filter((item) => item.status === 'quarantine').length);

	async function load(): Promise<void> {
		if (!library) return;
		loading = true;
		error = '';
		try {
			const payload = await api<{ items: InventoryItem[] }>(`/libraries/${library.id}/inventory`);
			items = payload.items;
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		if (library) void load();
	});

	function locationText(item: InventoryItem): string {
		return [item.location.freezer, item.location.rack, item.location.box, item.location.position]
			.filter(Boolean)
			.join(' / ');
	}

	function resetForm(item: InventoryItem | null): void {
		editing = item;
		kind = (item?.kind ?? 'strain') as InventoryKind;
		name = item?.name ?? '';
		alias = item?.alias ?? '';
		description = item?.description ?? '';
		organism = item?.organism ?? '';
		genotype = item?.genotype ?? '';
		sequence = item?.sequence ?? '';
		concentration = item?.concentration == null ? '' : String(item.concentration);
		concentrationUnit = item?.concentration_unit || 'ng/µL';
		quantity = String(item?.quantity ?? 0);
		quantityUnit = item?.quantity_unit || 'vials';
		freezer = item?.location.freezer ?? '';
		rack = item?.location.rack ?? '';
		box = item?.location.box ?? '';
		position = item?.location.position ?? '';
		status = (item?.status ?? 'available') as InventoryStatus;
		qc = (item?.qc ?? 'untested') as InventoryQc;
		tags = (item?.tags ?? []).join(', ');
	}

	function openCreate(): void {
		resetForm(null);
		formError = '';
		open = true;
	}

	function openEdit(item: InventoryItem): void {
		resetForm(item);
		formError = '';
		open = true;
	}

	function payload() {
		const concentrationValue = concentration.trim() === '' ? null : Number(concentration);
		if (concentrationValue !== null && (!Number.isFinite(concentrationValue) || concentrationValue < 0)) {
			throw new Error('Concentration must be a positive number.');
		}
		const quantityValue = Number(quantity);
		if (!Number.isFinite(quantityValue) || quantityValue < 0) {
			throw new Error('Quantity must be a positive number.');
		}
		return {
			kind,
			name: name.trim(),
			alias: alias.trim(),
			description: description.trim(),
			organism: organism.trim(),
			genotype: genotype.trim(),
			sequence: sequence.trim(),
			concentration: concentrationValue,
			concentration_unit: concentration?.trim() ? concentrationUnit.trim() : '',
			quantity: quantityValue,
			quantity_unit: quantityUnit.trim(),
			location: {
				freezer: freezer.trim(),
				rack: rack.trim(),
				box: box.trim(),
				position: position.trim()
			},
			status,
			qc,
			tags: tags
				.split(',')
				.map((tag) => tag.trim())
				.filter(Boolean)
		};
	}

	async function save(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (!library || !name.trim()) return;
		busy = true;
		formError = '';
		try {
			const body = payload();
			if (editing) {
				const result = await api<{ item: InventoryItem }>(`/inventory/${editing.id}`, {
					method: 'PATCH',
					body
				});
				items = items.map((item) => (item.id === editing?.id ? result.item : item));
				toasts.success(`Updated ${result.item.name}`);
			} else {
				const result = await api<{ item: InventoryItem }>(`/libraries/${library.id}/inventory`, {
					method: 'POST',
					body
				});
				items = [...items, result.item].sort((a, b) => a.name.localeCompare(b.name));
				toasts.success(`Added ${result.item.name}`);
			}
			open = false;
			await libraryState.reload();
		} catch (caught) {
			formError = caught instanceof Error ? caught.message : errorMessage(caught);
		} finally {
			busy = false;
		}
	}

	async function remove(item: InventoryItem): Promise<void> {
		if (!confirm(`Delete ${item.name}? The row leaves the shared inventory.`)) return;
		try {
			await api(`/inventory/${item.id}`, { method: 'DELETE' });
			items = items.filter((row) => row.id !== item.id);
			toasts.success(`Deleted ${item.name}`);
			await libraryState.reload();
		} catch (caught) {
			toasts.error(`Delete failed: ${errorMessage(caught)}`);
		}
	}
</script>

<div class="flex flex-col gap-5">
	<PageHeader
		title="Inventory"
		description="Strains, plasmids, primers, reagents and samples shared with everyone in this library."
	>
		<Button onclick={openCreate} disabled={!canEdit}><Plus /> New item</Button>
	</PageHeader>

	<div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
		{#each [{ label: 'Items', value: items.length }, { label: 'Low or depleted', value: lowCount }, { label: 'QC passed', value: qcCount }, { label: 'Quarantine', value: quarantineCount }] as stat (stat.label)}
			<div class="flex items-baseline justify-between border px-4 py-3">
				<span class="text-xs text-muted-foreground">{stat.label}</span>
				<span class="text-2xl font-semibold tabular-nums">{stat.value}</span>
			</div>
		{/each}
	</div>

	<div class="flex flex-wrap items-center gap-2">
		<label class="flex min-w-56 flex-1 items-center gap-2 border px-3 py-2">
			<Search class="size-4 text-muted-foreground" />
			<input
				class="min-w-0 flex-1 bg-transparent text-sm outline-none"
				type="search"
				placeholder="Search name, alias, description, tags…"
				bind:value={search}
			/>
		</label>
		<select class="h-9 border border-input bg-transparent px-2 text-sm" bind:value={kindFilter}>
			<option value="">All kinds</option>
			{#each KINDS as value (value)}<option value={value}>{KIND_LABEL[value]}</option>{/each}
		</select>
		<select class="h-9 border border-input bg-transparent px-2 text-sm" bind:value={statusFilter}>
			<option value="">All statuses</option>
			{#each STATUSES as value (value)}<option value={value}>{STATUS_LABEL[value]}</option>{/each}
		</select>
	</div>

	{#if error}
		<div class="border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
			{error}
		</div>
	{:else if loading}
		<div class="grid place-items-center border py-20"><Spinner /></div>
	{:else if items.length === 0}
		<EmptyState
			title="No inventory yet"
			description="Add the strains, plasmids and primers this library shares, or import them from SPICE GUI."
		>
			<Button onclick={openCreate} disabled={!canEdit}><Boxes /> Add the first item</Button>
		</EmptyState>
	{:else}
		<div class="overflow-x-auto border">
			<table class="w-full text-sm">
				<thead class="bg-muted/40 text-left text-xs text-muted-foreground">
					<tr>
						<th class="px-4 py-2 font-medium">Name</th>
						<th class="px-4 py-2 font-medium">Kind</th>
						<th class="px-4 py-2 font-medium">Location</th>
						<th class="px-4 py-2 font-medium">Quantity</th>
						<th class="px-4 py-2 font-medium">Status</th>
						<th class="px-4 py-2 font-medium">QC</th>
						<th class="px-4 py-2 font-medium">Tags</th>
						<th class="px-4 py-2"></th>
					</tr>
				</thead>
				<tbody>
					{#each filtered as item (item.id)}
						<tr class="border-t align-top">
							<td class="px-4 py-3">
								<div class="font-medium">{item.name}</div>
								{#if item.alias}<div class="text-xs text-muted-foreground">{item.alias}</div>{/if}
								{#if item.organism}<div class="text-xs text-muted-foreground">{item.organism}</div>{/if}
							</td>
							<td class="px-4 py-3"><Badge variant="secondary">{KIND_LABEL[item.kind]}</Badge></td>
							<td class="px-4 py-3 text-xs text-muted-foreground">{locationText(item) || '—'}</td>
							<td class="px-4 py-3 tabular-nums">{item.quantity} <span class="text-xs text-muted-foreground">{item.quantity_unit}</span></td>
							<td class="px-4 py-3"><Badge variant={item.status === 'low' || item.status === 'depleted' ? 'destructive' : 'secondary'}>{STATUS_LABEL[item.status]}</Badge></td>
							<td class="px-4 py-3 text-xs">{QC_LABEL[item.qc]}</td>
							<td class="px-4 py-3">
								<div class="flex flex-wrap gap-1">
									{#each item.tags as tag (tag)}<span class="border px-1.5 py-0.5 text-[11px] text-muted-foreground">{tag}</span>{/each}
								</div>
							</td>
							<td class="px-4 py-3">
								<div class="flex justify-end gap-1">
									<Button variant="ghost" size="icon" onclick={() => openEdit(item)} disabled={!canEdit} aria-label="Edit">
										<Pencil />
									</Button>
									<Button variant="ghost" size="icon" onclick={() => void remove(item)} disabled={!canEdit} aria-label="Delete">
										<Trash2 />
									</Button>
								</div>
							</td>
						</tr>
					{:else}
						<tr><td colspan="8" class="px-4 py-10 text-center text-sm text-muted-foreground">No items match the filters.</td></tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</div>

<Dialog.Root bind:open>
	<Dialog.Content class="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
		<form onsubmit={save}>
			<Dialog.Header>
				<Dialog.Title>{editing ? 'Edit item' : 'New item'}</Dialog.Title>
				<Dialog.Description>
					Shared with the library; SPICE GUI reads and writes the same records.
				</Dialog.Description>
			</Dialog.Header>
			<div class="grid gap-4 py-4">
				{#if formError}
					<div class="border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
						{formError}
					</div>
				{/if}
				<div class="grid gap-4 sm:grid-cols-2">
					<Field.Field>
						<Field.Label for="inv-name">Name</Field.Label>
						<Input id="inv-name" required maxlength={200} bind:value={name} />
					</Field.Field>
					<Field.Field>
						<Field.Label for="inv-kind">Kind</Field.Label>
						<select id="inv-kind" class="h-10 border border-input bg-transparent px-2 py-0 text-sm" bind:value={kind}>
							{#each KINDS as value (value)}<option value={value}>{KIND_LABEL[value]}</option>{/each}
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="inv-alias">Alias</Field.Label>
						<Input id="inv-alias" maxlength={200} bind:value={alias} />
					</Field.Field>
					<Field.Field>
						<Field.Label for="inv-organism">Organism</Field.Label>
						<Input id="inv-organism" maxlength={200} bind:value={organism} />
					</Field.Field>
					<Field.Field>
						<Field.Label for="inv-status">Status</Field.Label>
						<select id="inv-status" class="h-10 border border-input bg-transparent px-2 py-0 text-sm" bind:value={status}>
							{#each STATUSES as value (value)}<option value={value}>{STATUS_LABEL[value]}</option>{/each}
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="inv-qc">QC</Field.Label>
						<select id="inv-qc" class="h-10 border border-input bg-transparent px-2 py-0 text-sm" bind:value={qc}>
							{#each QC as value (value)}<option value={value}>{QC_LABEL[value]}</option>{/each}
						</select>
					</Field.Field>
					<Field.Field>
						<Field.Label for="inv-quantity">Quantity</Field.Label>
						<div class="flex gap-2">
							<Input id="inv-quantity" type="number" min="0" step="any" bind:value={quantity} />
							<Input class="w-24" maxlength={24} bind:value={quantityUnit} aria-label="Unit" />
						</div>
					</Field.Field>
					<Field.Field>
						<Field.Label for="inv-concentration">Concentration</Field.Label>
						<div class="flex gap-2">
							<Input id="inv-concentration" type="number" min="0" step="any" bind:value={concentration} />
							<Input class="w-24" maxlength={24} bind:value={concentrationUnit} aria-label="Unit" />
						</div>
					</Field.Field>
				</div>
				<div class="grid gap-4 sm:grid-cols-4">
					<Field.Field><Field.Label for="inv-freezer">Freezer</Field.Label><Input id="inv-freezer" bind:value={freezer} /></Field.Field>
					<Field.Field><Field.Label for="inv-rack">Rack</Field.Label><Input id="inv-rack" bind:value={rack} /></Field.Field>
					<Field.Field><Field.Label for="inv-box">Box</Field.Label><Input id="inv-box" bind:value={box} /></Field.Field>
					<Field.Field><Field.Label for="inv-position">Position</Field.Label><Input id="inv-position" bind:value={position} /></Field.Field>
				</div>
				<Field.Field>
					<Field.Label for="inv-genotype">Genotype</Field.Label>
					<Textarea id="inv-genotype" rows={2} bind:value={genotype} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="inv-sequence">Sequence or notes</Field.Label>
					<Textarea id="inv-sequence" rows={3} bind:value={sequence} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="inv-description">Description</Field.Label>
					<Textarea id="inv-description" rows={2} bind:value={description} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="inv-tags">Tags, comma separated</Field.Label>
					<Input id="inv-tags" bind:value={tags} />
				</Field.Field>
			</div>
			<Dialog.Footer>
				<Button type="button" variant="outline" onclick={() => (open = false)}>Cancel</Button>
				<Button type="submit" disabled={busy || !name.trim()}>{editing ? 'Save' : 'Create'}</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
