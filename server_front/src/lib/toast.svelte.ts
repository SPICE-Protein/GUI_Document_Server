export type ToastKind = 'info' | 'success' | 'error';

export interface ToastItem {
	id: string;
	message: string;
	kind: ToastKind;
}

// crypto.randomUUID is only exposed in secure contexts. The server is often
// reached over plain HTTP on a LAN address, where the call throws.
function toastId(): string {
	if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
		return crypto.randomUUID();
	}
	return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

class ToastStore {
	items = $state<ToastItem[]>([]);

	push(message: string, kind: ToastKind = 'info'): void {
		const id = toastId();
		this.items = [...this.items, { id, message, kind }];
		setTimeout(() => this.dismiss(id), 5000);
	}

	success(message: string): void {
		this.push(message, 'success');
	}

	error(message: string): void {
		this.push(message, 'error');
	}

	dismiss(id: string): void {
		this.items = this.items.filter((item) => item.id !== id);
	}
}

export const toasts = new ToastStore();
