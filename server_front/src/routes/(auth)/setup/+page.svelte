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

	let labName = $state('');
	let displayName = $state('');
	let email = $state('');
	let password = $state('');
	let confirmPassword = $state('');
	let busy = $state(false);
	let error = $state('');

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		if (password !== confirmPassword) {
			error = 'The two passwords do not match.';
			return;
		}
		busy = true;
		try {
			await auth.setup(email.trim(), password, displayName.trim(), labName.trim());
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
			<h1 class="text-2xl font-semibold tracking-tight">Set up the server</h1>
			<p class="text-sm text-muted-foreground">
				This runs once. It creates the first administrator and names the server after your lab.
			</p>
		</div>

		{#if !auth.server?.setup_required}
			<Alert.Root>
				<Alert.Title>Already set up</Alert.Title>
				<Alert.Description>This server already has accounts. Sign in instead.</Alert.Description>
			</Alert.Root>
			<Button href="/login" class="w-full">Go to sign in</Button>
		{:else}
			{#if error}
				<Alert.Root variant="destructive">
					<Alert.Title>Setup failed</Alert.Title>
					<Alert.Description>{error}</Alert.Description>
				</Alert.Root>
			{/if}

			<Field.Group>
				<Field.Field>
					<Field.Label for="setup-lab">Lab name</Field.Label>
					<Input id="setup-lab" placeholder="Zhang Lab" required bind:value={labName} />
					<Field.Description>
						Shown in the sidebar, page title and sign-in screen.
					</Field.Description>
				</Field.Field>
				<Field.Field>
					<Field.Label for="setup-name">Your name</Field.Label>
					<Input id="setup-name" placeholder="Jane Doe" bind:value={displayName} />
				</Field.Field>
				<Field.Field>
					<Field.Label for="setup-email">Administrator email</Field.Label>
					<Input
						id="setup-email"
						type="email"
						autocomplete="email"
						placeholder="you@lab.org"
						required
						bind:value={email}
					/>
					<Field.Description>You sign in with this address.</Field.Description>
				</Field.Field>
				<Field.Field>
					<Field.Label for="setup-password">Password</Field.Label>
					<Input
						id="setup-password"
						type="password"
						autocomplete="new-password"
						required
						minlength={8}
						bind:value={password}
					/>
				</Field.Field>
				<Field.Field>
					<Field.Label for="setup-confirm">Confirm password</Field.Label>
					<Input
						id="setup-confirm"
						type="password"
						autocomplete="new-password"
						required
						bind:value={confirmPassword}
					/>
				</Field.Field>
				<Field.Field>
					<Button type="submit" class="w-full" disabled={busy}>
						{#if busy}<Spinner />{/if}
						{busy ? 'Setting up…' : 'Create administrator'}
					</Button>
				</Field.Field>
			</Field.Group>
		{/if}
	</form>
</AuthFrame>
