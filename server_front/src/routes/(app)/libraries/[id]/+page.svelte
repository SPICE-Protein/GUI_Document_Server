<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';

	const id = page.params.id;
	void goto(`/libraries/${id}/files`, { replaceState: true });
</script>

<p class="text-sm text-muted-foreground">Opening library…</p>
