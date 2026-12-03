export function formatDate(value: string | null | undefined): string {
	if (!value) return '—';
	return new Intl.DateTimeFormat(undefined, {
		year: 'numeric',
		month: 'short',
		day: '2-digit',
		hour: '2-digit',
		minute: '2-digit'
	}).format(new Date(value));
}

export function formatDateShort(value: string | null | undefined): string {
	if (!value) return '—';
	return new Intl.DateTimeFormat(undefined, { month: 'short', day: '2-digit' }).format(
		new Date(value)
	);
}

export function relativeTime(value: string | null | undefined): string {
	if (!value) return '—';
	const then = new Date(value).getTime();
	const seconds = Math.round((then - Date.now()) / 1000);
	const divisions: [number, Intl.RelativeTimeFormatUnit][] = [
		[60, 'second'],
		[60, 'minute'],
		[24, 'hour'],
		[7, 'day'],
		[4.345, 'week'],
		[12, 'month'],
		[Number.POSITIVE_INFINITY, 'year']
	];
	let duration = seconds;
	for (const [amount, unit] of divisions) {
		if (Math.abs(duration) < amount) {
			return new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' }).format(
				Math.round(duration),
				unit
			);
		}
		duration /= amount;
	}
	return formatDate(value);
}

export function formatSize(bytes: number | null | undefined): string {
	if (!bytes) return '0 B';
	const units = ['B', 'KB', 'MB', 'GB', 'TB'];
	let value = bytes;
	let unit = 0;
	while (value >= 1024 && unit < units.length - 1) {
		value /= 1024;
		unit += 1;
	}
	return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function initials(name: string): string {
	return name
		.split(/\s+/)
		.filter(Boolean)
		.slice(0, 2)
		.map((part) => part[0]?.toUpperCase() ?? '')
		.join('');
}

export function fileKindLabel(kind: string): string {
	switch (kind) {
		case 'figure':
			return 'Figure';
		case 'data':
			return 'Data';
		case 'project':
			return 'Project';
		case 'document':
			return 'Document';
		case 'image':
			return 'Image';
		case 'table':
			return 'Table';
		case 'archive':
			return 'Archive';
		default:
			return 'File';
	}
}

export function humanEvent(type: string): string {
	return type.replace(/[._]/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}
