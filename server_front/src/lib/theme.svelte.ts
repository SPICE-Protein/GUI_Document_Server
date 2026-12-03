const STORAGE_KEY = 'sgds-theme';

class ThemeStore {
	dark = $state(false);

	init(): void {
		if (typeof localStorage === 'undefined') return;
		const saved = localStorage.getItem(STORAGE_KEY);
		this.dark = saved
			? saved === 'dark'
			: window.matchMedia('(prefers-color-scheme: dark)').matches;
		this.apply();
	}

	toggle(): void {
		this.dark = !this.dark;
		if (typeof localStorage !== 'undefined') {
			localStorage.setItem(STORAGE_KEY, this.dark ? 'dark' : 'light');
		}
		this.apply();
	}

	private apply(): void {
		if (typeof document === 'undefined') return;
		document.documentElement.classList.toggle('dark', this.dark);
	}
}

export const theme = new ThemeStore();
