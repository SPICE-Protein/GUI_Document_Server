<script lang="ts">
	import { auth } from '#lib/auth.svelte.js';
	import { Badge } from '#lib/components/ui/badge/index.js';
	import { FolderKanban, MessagesSquare, ShieldCheck } from '@lucide/svelte';
	import type { Snippet } from 'svelte';

	let { children }: { children: Snippet } = $props();
</script>

<div class="grid min-h-svh lg:grid-cols-2">
	<div
		class="relative hidden overflow-hidden border-r bg-sidebar p-10 lg:flex lg:flex-col lg:justify-between"
	>
		<div
			class="pointer-events-none absolute inset-0 opacity-35"
			style="background:
				radial-gradient(60% 55% at 15% 10%, {auth.server?.accent_color ?? '#2563eb'} 0%, transparent 70%),
				radial-gradient(50% 45% at 90% 85%, {auth.server?.accent_color ?? '#2563eb'} 0%, transparent 70%);"
		></div>
		<div class="relative">
			<div class="flex items-center gap-3">
				<div class="flex size-9 items-center justify-center bg-primary text-primary-foreground">
					<FolderKanban class="size-5" />
				</div>
				<div>
					<p class="text-sm font-semibold tracking-[0.18em] uppercase">
						{auth.server?.lab_name ?? 'SPICE Lab'}
					</p>
					<p class="text-xs text-muted-foreground">
						{auth.server?.server_name ?? 'SPICE GUI Document Server'}
					</p>
				</div>
			</div>
			<h1 class="mt-14 max-w-md text-4xl leading-tight font-semibold text-balance">
				{auth.server?.description || 'One place for our protocols, figures and lab notebooks.'}
			</h1>
			<p class="mt-4 max-w-md text-sm leading-relaxed text-muted-foreground">
				The desktop application keeps working offline. This server adds shared libraries, edit
				leases, discussions and the lab project board.
			</p>
		</div>
		<div class="relative grid gap-4">
			<div class="flex items-start gap-3 border-t pt-4">
				<ShieldCheck class="mt-0.5 size-4 text-primary" />
				<div>
					<p class="text-sm font-medium">Locked before editing</p>
					<p class="text-xs text-muted-foreground">
						A document has one writer at a time; everyone else sees the lease.
					</p>
				</div>
			</div>
			<div class="flex items-start gap-3 border-t pt-4">
				<MessagesSquare class="mt-0.5 size-4 text-primary" />
				<div>
					<p class="text-sm font-medium">Threads stay next to the files</p>
					<p class="text-xs text-muted-foreground">
						Discussions can point at documents without copying them.
					</p>
				</div>
			</div>
			<div class="flex items-center justify-between pt-2">
				<Badge variant="secondary">Server {auth.server?.version ?? ''}</Badge>
				<span class="text-xs text-muted-foreground">Local-first · SQLite · FastAPI</span>
			</div>
		</div>
	</div>
	<div class="flex items-center justify-center px-6 py-10">
		<div class="w-full max-w-sm">
			<div class="mb-8 flex items-center gap-3 lg:hidden">
				<div class="flex size-9 items-center justify-center bg-primary text-primary-foreground">
					<FolderKanban class="size-5" />
				</div>
				<div>
					<p class="text-sm font-semibold">{auth.server?.lab_name ?? 'SPICE Lab'}</p>
					<p class="text-xs text-muted-foreground">
						{auth.server?.server_name ?? 'Document Server'}
					</p>
				</div>
			</div>
			{@render children()}
		</div>
	</div>
</div>
