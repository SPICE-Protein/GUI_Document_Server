import { api } from './api/client.js';
import type { Library } from './api/types.js';

class LibraryStore {
	items = $state<Library[]>([]);
	loading = $state(false);
	loaded = $state(false);

	async load(force = false): Promise<void> {
		if (this.loading) return;
		if (this.loaded && !force) return;
		this.loading = true;
		try {
			const payload = await api<{ libraries: Library[] }>('/libraries');
			this.items = payload.libraries;
			this.loaded = true;
		} finally {
			this.loading = false;
		}
	}

	byId(id: string): Library | undefined {
		return this.items.find((item) => item.id === id);
	}

	upsert(library: Library): void {
		const index = this.items.findIndex((item) => item.id === library.id);
		this.items =
			index === -1
				? [...this.items, library]
				: this.items.map((item, i) => (i === index ? library : item));
	}
}

export const libraries = new LibraryStore();
