<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		title,
		description = '',
		children
	}: { title: string; description?: string; children?: Snippet } = $props();
</script>

<div class="flex flex-col items-center justify-center border border-dashed px-6 py-14 text-center">
	<p class="text-sm font-medium">{title}</p>
	{#if description}
		<p class="mt-1 max-w-md text-sm text-muted-foreground">{description}</p>
	{/if}
	{#if children}
		<div class="mt-4">{@render children()}</div>
	{/if}
</div>
