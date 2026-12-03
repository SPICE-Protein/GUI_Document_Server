<script lang="ts">
	import { goto } from '$app/navigation';
	import { auth } from '#lib/auth.svelte.js';
	import { errorMessage } from '#lib/api/client.js';
	import AuthFrame from '#lib/components/auth-frame.svelte';
	import * as Alert from '#lib/components/ui/alert/index.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import { Spinner } from '#lib/components/ui/spinner/index.js';

	let email = $state('');
	let password = $state('');
	let busy = $state(false);
	let error = $state('');

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		busy = true;
		error = '';
		try {
			await auth.login(email.trim(), password);
			await goto('/');
		} catch (caught) {
			error = errorMessage(caught);
		} finally {
			busy = false;
		}
	}
</script>

<AuthFrame>
	<form class="flex flex-col gap-6" onsubmit={submit}>
		<div class="flex flex-col gap-1">
			<h1 class="text-2xl font-semibold tracking-tight">Sign in</h1>
			<p class="text-sm text-muted-foreground">
				Continue to {auth.server?.lab_name ?? 'the document server'}.
			</p>
		</div>

		{#if error}
			<Alert.Root variant="destructive">
				<Alert.Title>Could not sign in</Alert.Title>
				<Alert.Description>{error}</Alert.Description>
			</Alert.Root>
		{/if}

		<Field.Group>
			<Field.Field>
				<Field.Label for="login-email">Email</Field.Label>
				<Input
					id="login-email"
					type="email"
					name="username"
					autocomplete="email"
					placeholder="you@lab.org"
					required
					bind:value={email}
				/>
			</Field.Field>
			<Field.Field>
				<Field.Label for="login-password">Password</Field.Label>
				<Input
					id="login-password"
					type="password"
					autocomplete="current-password"
					required
					bind:value={password}
				/>
			</Field.Field>
			<Field.Field>
				<Button type="submit" class="w-full" disabled={busy}>
					{#if busy}<Spinner />{/if}
					{busy ? 'Signing in…' : 'Sign in'}
				</Button>
			</Field.Field>
		</Field.Group>

		<Field.Separator>Lab access</Field.Separator>

		<Field.Field>
			<p class="text-sm text-muted-foreground">
				{#if auth.server?.setup_required}
					This server has not been set up yet.
					<a class="font-medium text-foreground underline underline-offset-4" href="/setup">
						Create the first administrator
					</a>.
				{:else if auth.server?.registration.open}
					New to this server?
					<a class="font-medium text-foreground underline underline-offset-4" href="/register">
						Create an account
					</a>.
				{:else if auth.server?.registration.invite_required}
					Registration is invitation-only. Ask a lab administrator for a code, then
					<a class="font-medium text-foreground underline underline-offset-4" href="/register">
						register
					</a>.
				{:else}
					Registration is closed. Ask a lab administrator for an account.
				{/if}
			</p>
		</Field.Field>

		<p class="text-xs text-muted-foreground">
			{auth.server?.server_name ?? 'SPICE GUI Document Server'} · {auth.server?.version ?? ''}
		</p>
	</form>
</AuthFrame>
