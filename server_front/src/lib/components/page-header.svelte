<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		title,
		description = '',
		children
	}: { title: string; description?: string; children?: Snippet } = $props();
</script>

<div class="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
	<div class="min-w-0">
		<h1 class="truncate text-2xl font-semibold tracking-tight">{title}</h1>
		{#if description}
			<p class="mt-1 max-w-2xl text-sm text-muted-foreground">{description}</p>
		{/if}
	</div>
	{#if children}
		<div class="flex shrink-0 flex-wrap items-center gap-2">
			{@render children()}
		</div>
	{/if}
</div>
