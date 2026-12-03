<script lang="ts">
	import { goto } from '$app/navigation';
	import { auth } from '#lib/auth.svelte.js';
	import { libraries as libraryStore } from '#lib/libraries.svelte.js';
	import { initials } from '#lib/format.js';
	import type { ServerInfo } from '#lib/api/types.js';
	import * as Avatar from '#lib/components/ui/avatar/index.js';
	import * as DropdownMenu from '#lib/components/ui/dropdown-menu/index.js';
	import * as Sidebar from '#lib/components/ui/sidebar/index.js';
	import {
		Boxes,
		FolderKanban,
		FolderOpen,
		Gauge,
		Library,
		LogOut,
		MessagesSquare,
		Plus,
		Settings,
		ShieldCheck,
		UserRound
	} from '@lucide/svelte';
	import { useSidebar } from '#lib/components/ui/sidebar/context.svelte.js';

	let { server, path }: { server: ServerInfo | null; path: string } = $props();

	const sidebar = useSidebar();
	const user = $derived(auth.user);
	const nav = [
		{ title: 'Overview', url: '/', icon: Gauge },
		{ title: 'Libraries', url: '/libraries', icon: Library },
		{ title: 'Threads', url: '/threads', icon: MessagesSquare },
		{ title: 'Boards', url: '/boards', icon: FolderKanban },
		{ title: 'Inventory', url: '/inventory', icon: Boxes }
	];
	const management = $derived(
		auth.isAdmin
			? [
					{ title: 'Server settings', url: '/admin', icon: ShieldCheck },
					{ title: 'Account', url: '/account', icon: Settings }
				]
			: [{ title: 'Account', url: '/account', icon: Settings }]
	);

	function isActive(url: string): boolean {
		if (url === '/') return path === '/';
		return path === url || path.startsWith(`${url}/`);
	}

	async function signOut(): Promise<void> {
		await auth.logout();
		await goto('/login');
	}
</script>

<Sidebar.Root collapsible="icon">
	<Sidebar.Header>
		<Sidebar.Menu>
			<Sidebar.MenuItem>
				<Sidebar.MenuButton size="lg" tooltipContent={server?.lab_name ?? 'SPICE Lab'}>
					{#snippet child({ props })}
						<a href="/" {...props}>
							<div
								class="flex aspect-square size-8 items-center justify-center bg-sidebar-primary text-sidebar-primary-foreground"
							>
								<FolderKanban class="size-4" />
							</div>
							<div class="grid flex-1 text-start text-sm leading-tight">
								<span class="truncate font-semibold">{server?.lab_name ?? 'SPICE Lab'}</span>
								<span class="truncate text-xs text-muted-foreground">
									{server?.server_name ?? 'Document Server'}
								</span>
							</div>
						</a>
					{/snippet}
				</Sidebar.MenuButton>
			</Sidebar.MenuItem>
		</Sidebar.Menu>
	</Sidebar.Header>

	<Sidebar.Content>
		<Sidebar.Group>
			<Sidebar.GroupLabel>Workspace</Sidebar.GroupLabel>
			<Sidebar.Menu>
				{#each nav as item (item.url)}
					<Sidebar.MenuItem>
						<Sidebar.MenuButton isActive={isActive(item.url)} tooltipContent={item.title}>
							{#snippet child({ props })}
								<a href={item.url} {...props}>
									<item.icon />
									<span>{item.title}</span>
								</a>
							{/snippet}
						</Sidebar.MenuButton>
					</Sidebar.MenuItem>
				{/each}
			</Sidebar.Menu>
		</Sidebar.Group>

		<Sidebar.Group>
			<Sidebar.GroupLabel>Libraries</Sidebar.GroupLabel>
			<Sidebar.Menu>
				{#each libraryStore.items.slice(0, 8) as library (library.id)}
					<Sidebar.MenuItem>
						<Sidebar.MenuButton
							isActive={path.startsWith(`/libraries/${library.id}`)}
							tooltipContent={library.name}
						>
							{#snippet child({ props })}
								<a href={`/libraries/${library.id}/files`} {...props}>
									<FolderOpen />
									<span class="truncate">{library.name}</span>
								</a>
							{/snippet}
						</Sidebar.MenuButton>
					</Sidebar.MenuItem>
				{/each}
				<Sidebar.MenuItem>
					<Sidebar.MenuButton isActive={path === '/libraries'} tooltipContent="All libraries">
						{#snippet child({ props })}
							<a href="/libraries" {...props}>
								<Plus />
								<span>All libraries</span>
							</a>
						{/snippet}
					</Sidebar.MenuButton>
				</Sidebar.MenuItem>
			</Sidebar.Menu>
		</Sidebar.Group>

		<Sidebar.Group class="mt-auto">
			<Sidebar.GroupLabel>Manage</Sidebar.GroupLabel>
			<Sidebar.Menu>
				{#each management as item (item.url)}
					<Sidebar.MenuItem>
						<Sidebar.MenuButton isActive={path === item.url} tooltipContent={item.title}>
							{#snippet child({ props })}
								<a href={item.url} {...props}>
									<item.icon />
									<span>{item.title}</span>
								</a>
							{/snippet}
						</Sidebar.MenuButton>
					</Sidebar.MenuItem>
				{/each}
			</Sidebar.Menu>
		</Sidebar.Group>
	</Sidebar.Content>

	<Sidebar.Footer>
		<Sidebar.Menu>
			<Sidebar.MenuItem>
				<DropdownMenu.Root>
					<DropdownMenu.Trigger>
						{#snippet child({ props })}
							<Sidebar.MenuButton size="lg" {...props}>
								<Avatar.Root class="size-8 rounded-none">
									<Avatar.Fallback class="rounded-none text-xs">
										{initials(user?.display_name ?? 'U')}
									</Avatar.Fallback>
								</Avatar.Root>
								<div class="grid flex-1 text-start text-sm leading-tight">
									<span class="truncate font-medium">{user?.display_name ?? 'Account'}</span>
									<span class="truncate text-xs text-muted-foreground">
										{user?.username ?? ''}
									</span>
								</div>
							</Sidebar.MenuButton>
						{/snippet}
					</DropdownMenu.Trigger>
					<DropdownMenu.Content
						class="w-56"
						side={sidebar.isMobile ? 'bottom' : 'right'}
						align="end"
						sideOffset={4}
					>
						<DropdownMenu.Label>
							<div class="grid text-sm">
								<span class="font-medium">{user?.display_name}</span>
								<span class="text-xs text-muted-foreground">{user?.username}</span>
							</div>
						</DropdownMenu.Label>
						<DropdownMenu.Separator />
						<DropdownMenu.Item onSelect={() => goto('/account')}>
							<UserRound />
							Account
						</DropdownMenu.Item>
						{#if auth.isAdmin}
							<DropdownMenu.Item onSelect={() => goto('/admin')}>
								<ShieldCheck />
								Server settings
							</DropdownMenu.Item>
						{/if}
						<DropdownMenu.Separator />
						<DropdownMenu.Item onSelect={() => void signOut()}>
							<LogOut />
							Sign out
						</DropdownMenu.Item>
					</DropdownMenu.Content>
				</DropdownMenu.Root>
			</Sidebar.MenuItem>
		</Sidebar.Menu>
	</Sidebar.Footer>
	<Sidebar.Rail />
</Sidebar.Root>
