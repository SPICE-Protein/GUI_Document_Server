<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { onMount, untrack } from 'svelte';
	import { auth } from '#lib/auth.svelte.js';
	import { libraries } from '#lib/libraries.svelte.js';
	import { theme } from '#lib/theme.svelte.js';
	import AppSidebar from '#lib/components/app-sidebar.svelte';
	import * as Sidebar from '#lib/components/ui/sidebar/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';
	import { BookOpen, ChevronRight, Moon, Sun } from '@lucide/svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	onMount(() => theme.init());

	$effect(() => {
		if (!auth.ready) return;
		if (auth.server?.setup_required) {
			void goto('/setup', { replaceState: true });
		} else if (!auth.user) {
			void goto('/login', { replaceState: true });
		}
	});

	$effect(() => {
		const user = auth.user;
		if (!user) return;
		// Loading flips the store's reactive flags; keep those reads out of the
		// dependency set so the effect does not reload itself.
		untrack(() => void libraries.load());
	});

	const crumbs = $derived.by(() => {
		const path = page.url.pathname;
		if (path === '/') return ['Overview'];
		if (path === '/libraries') return ['Libraries'];
		if (path.startsWith('/libraries/')) {
			const id = path.split('/')[2] ?? '';
			const name = libraries.byId(id)?.name ?? 'Library';
			const section = path.split('/')[3];
			const labels: Record<string, string> = {
				files: 'Files',
				threads: 'Threads',
				boards: 'Boards',
				members: 'Members'
			};
			const items = ['Libraries', name];
			if (section && labels[section]) items.push(labels[section]);
			return items;
		}
		if (path === '/threads') return ['Threads'];
		if (path === '/boards') return ['Boards'];
		if (path === '/admin') return ['Server settings'];
		if (path === '/account') return ['Account'];
		return ['Overview'];
	});
</script>

{#if auth.ready && auth.user && !auth.server?.setup_required}
	<Sidebar.Provider>
		<AppSidebar server={auth.server} path={page.url.pathname} />
		<Sidebar.Inset>
			<header class="flex h-16 shrink-0 items-center gap-3 border-b px-4 md:px-6">
				<Sidebar.Trigger />
				<nav class="flex min-w-0 items-center gap-1.5 text-sm text-muted-foreground">
					{#each crumbs as crumb, index (crumb)}
						{#if index > 0}
							<ChevronRight class="size-3.5 shrink-0" />
						{/if}
						<span
							class={index === crumbs.length - 1
								? 'truncate font-medium text-foreground'
								: 'truncate'}
						>
							{crumb}
						</span>
					{/each}
				</nav>
				<div class="ms-auto flex items-center gap-1">
					<Button
						variant="ghost"
						size="icon-sm"
						onclick={() => theme.toggle()}
						aria-label="Toggle theme"
					>
						{#if theme.dark}<Sun />{:else}<Moon />{/if}
					</Button>
					<Button variant="ghost" size="icon-sm" href="/api/docs" aria-label="API documentation">
						<BookOpen />
					</Button>
				</div>
			</header>
			<main class="flex-1 p-4 md:p-6">
				{@render children()}
			</main>
		</Sidebar.Inset>
	</Sidebar.Provider>
{:else}
	<div class="flex min-h-svh items-center justify-center">
		<Spinner class="size-6 text-muted-foreground" />
	</div>
{/if}
