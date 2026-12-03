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

	let displayName = $state('');
	let email = $state('');
	let password = $state('');
	let confirmPassword = $state('');
	let inviteCode = $state('');
	let busy = $state(false);
	let error = $state('');

	const inviteRequired = $derived(auth.server?.registration.mode === 'invite');
	const closed = $derived(auth.server?.registration.mode === 'closed');

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		if (password !== confirmPassword) {
			error = 'The two passwords do not match.';
			return;
		}
		busy = true;
		try {
			await auth.register({
				username: email.trim(),
				password,
				displayName: displayName.trim(),
				inviteCode: inviteCode.trim()
			});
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
			<h1 class="text-2xl font-semibold tracking-tight">Create an account</h1>
			<p class="text-sm text-muted-foreground">
				Join {auth.server?.lab_name ?? 'this lab'} on {auth.server?.server_name ??
					'the document server'}.
			</p>
		</div>

		{#if closed}
			<Alert.Root>
				<Alert.Title>Registration is closed</Alert.Title>
				<Alert.Description>
					Ask a lab administrator to create an account and invite you to a library.
				</Alert.Description>
			</Alert.Root>
			<Button href="/login" variant="outline" class="w-full">Back to sign in</Button>
		{:else}
			{#if error}
				<Alert.Root variant="destructive">
					<Alert.Title>Could not create the account</Alert.Title>
					<Alert.Description>{error}</Alert.Description>
				</Alert.Root>
			{/if}

			<Field.Group>
				<Field.Field>
					<Field.Label for="register-name">Display name</Field.Label>
					<Input
						id="register-name"
						autocomplete="name"
						placeholder="Jane Doe"
						bind:value={displayName}
					/>
					<Field.Description>Shown on threads, comments and locked documents.</Field.Description>
				</Field.Field>
				<Field.Field>
					<Field.Label for="register-email">Email</Field.Label>
					<Input
						id="register-email"
						type="email"
						autocomplete="email"
						placeholder="you@lab.org"
						required
						bind:value={email}
					/>
					<Field.Description>You sign in with this address.</Field.Description>
				</Field.Field>
				<Field.Field>
					<Field.Label for="register-password">Password</Field.Label>
					<Input
						id="register-password"
						type="password"
						autocomplete="new-password"
						required
						minlength={8}
						bind:value={password}
					/>
					<Field.Description>At least 8 characters.</Field.Description>
				</Field.Field>
				<Field.Field>
					<Field.Label for="register-confirm">Confirm password</Field.Label>
					<Input
						id="register-confirm"
						type="password"
						autocomplete="new-password"
						required
						bind:value={confirmPassword}
					/>
				</Field.Field>
				{#if inviteRequired}
					<Field.Field>
						<Field.Label for="register-invite">Invitation code</Field.Label>
						<Input
							id="register-invite"
							placeholder="SGDS-XXXXXX-XXXXXX"
							required
							autocomplete="off"
							class="font-mono uppercase"
							bind:value={inviteCode}
						/>
						<Field.Description>The code is issued by a lab administrator.</Field.Description>
					</Field.Field>
				{/if}
				<Field.Field>
					<Button type="submit" class="w-full" disabled={busy}>
						{#if busy}<Spinner />{/if}
						{busy ? 'Creating account…' : 'Create account'}
					</Button>
				</Field.Field>
			</Field.Group>

			<p class="text-center text-sm text-muted-foreground">
				Already have an account?
				<a class="font-medium text-foreground underline underline-offset-4" href="/login">
					Sign in
				</a>
			</p>
		{/if}
	</form>
</AuthFrame>
