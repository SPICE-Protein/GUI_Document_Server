import type { LibraryDetail } from './api/types.js';

export interface LibraryState {
	library: LibraryDetail | null;
	loading: boolean;
	error: string;
	reload: () => Promise<void>;
}

export const LIBRARY_CONTEXT = Symbol('sgds-library');
