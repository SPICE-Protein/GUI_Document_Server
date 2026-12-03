<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { auth } from '#lib/auth.svelte.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	$effect(() => {
		if (!auth.ready) return;
		const path = page.url.pathname;
		if (auth.server?.setup_required && path !== '/setup') {
			void goto('/setup', { replaceState: true });
		} else if (!auth.server?.setup_required && auth.user) {
			void goto('/', { replaceState: true });
		}
	});
</script>

{#if auth.ready}
	{@render children()}
{:else}
	<div class="flex min-h-svh items-center justify-center">
		<Spinner class="size-6 text-muted-foreground" />
	</div>
{/if}
