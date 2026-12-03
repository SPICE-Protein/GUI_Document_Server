<script lang="ts">
	import './layout.css';
	import favicon from '#lib/assets/favicon.svg';
	import ToastHost from '#lib/components/toast-host.svelte';
	import { auth } from '#lib/auth.svelte.js';
	import { onMount } from 'svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	onMount(() => {
		void auth.bootstrap();
	});
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>{auth.server?.lab_name ?? 'SPICE GUI Document Server'}</title>
	{#if auth.server?.accent_color}
		<meta name="theme-color" content={auth.server.accent_color} />
	{/if}
</svelte:head>

{@render children()}
<ToastHost />
