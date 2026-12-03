<script lang="ts">
	import { toasts } from '#lib/toast.svelte.js';
	import XIcon from '@lucide/svelte/icons/x';
</script>

<div class="fixed right-4 bottom-4 z-50 flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2">
	{#each toasts.items as item (item.id)}
		<div
			class="flex items-start gap-3 border px-4 py-3 text-sm shadow-lg backdrop-blur {item.kind ===
			'error'
				? 'border-destructive/40 bg-destructive/10 text-destructive'
				: item.kind === 'success'
					? 'border-primary/40 bg-primary/10 text-foreground'
					: 'border-border bg-background/95 text-foreground'}"
		>
			<span class="flex-1">{item.message}</span>
			<button
				type="button"
				class="text-muted-foreground hover:text-foreground"
				onclick={() => toasts.dismiss(item.id)}
				aria-label="Dismiss"
			>
				<XIcon class="size-4" />
			</button>
		</div>
	{/each}
</div>
