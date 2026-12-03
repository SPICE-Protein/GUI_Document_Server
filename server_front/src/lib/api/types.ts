export type Role = 'owner' | 'editor' | 'viewer';
export type RegistrationMode = 'invite' | 'open' | 'closed';

export interface BriefUser {
	id: string;
	username?: string;
	display_name: string;
}

export interface User extends BriefUser {
	username: string;
	role: 'admin' | 'user';
	disabled: boolean;
	orcid: string | null;
	created_at: string | null;
	last_login_at: string | null;
}

export interface ServerInfo {
	version: string;
	lab_name: string;
	server_name: string;
	description: string;
	accent_color: string;
	setup_required: boolean;
	registration: { mode: RegistrationMode; invite_required: boolean; open: boolean };
}

export interface SessionPayload {
	user: User;
	csrf: string;
	csrf_header?: string;
	expires_at: string;
	library?: { id: string; name: string };
}

export interface Library {
	id: string;
	name: string;
	description: string;
	role: Role;
	created_by: string;
	created_at: string;
	updated_at: string;
	member_count?: number;
	document_count?: number;
}

export interface LibraryDetail extends Library {
	counts: {
		members: number;
		documents: number;
		folders: number;
		threads: number;
		boards: number;
		inventory: number;
		posts: number;
		tasks: number;
		bytes: number;
	};
}

export interface Folder {
	id: string;
	library_id: string;
	parent_id: string | null;
	name: string;
	created_at: string;
	updated_at: string;
	document_count?: number;
	child_count?: number;
}

export interface FolderNode extends Folder {
	children: FolderNode[];
	documents: DocumentItem[];
}

export interface LockInfo {
	id: string;
	document_id: string;
	user: BriefUser | null;
	created_at: string;
	heartbeat_at: string;
	expires_at: string;
}

export interface DocumentItem {
	id: string;
	library_id: string;
	folder_id: string | null;
	name: string;
	kind: string;
	mime: string;
	size: number;
	sha256: string;
	version: number;
	note: string;
	created_by: string;
	created_by_name: string;
	updated_by: string;
	updated_by_name: string;
	created_at: string;
	updated_at: string;
	deleted_at: string | null;
	lock: LockInfo | null;
}

export interface DocumentVersion {
	id: string;
	version: number;
	sha256: string;
	size: number;
	mime: string;
	note: string;
	created_by: string;
	created_by_name: string;
	created_at: string;
}

export interface ThreadCategory {
	id: string;
	library_id: string;
	name: string;
	position: number;
	thread_count?: number;
	created_at: string;
}

export interface Thread {
	id: string;
	library_id: string;
	category_id: string | null;
	category_name: string;
	title: string;
	author: BriefUser;
	pinned: boolean;
	locked: boolean;
	solved: boolean;
	post_count: number;
	unread: number;
	last_post_author: string;
	created_at: string;
	updated_at: string;
	last_post_at: string;
}

export interface Attachment {
	id: string;
	name: string;
	kind: string;
	mime: string;
	size: number;
	version: number;
	updated_at: string;
}

export interface Post {
	id: string;
	thread_id: string;
	parent_id: string | null;
	author: BriefUser;
	body_md: string;
	deleted: boolean;
	created_at: string;
	edited_at: string | null;
	attachments: Attachment[];
}

export interface BoardColumn {
	id: string;
	name: string;
	color: string;
	wip_limit: number | null;
	dod: string;
	done: boolean;
}

export interface Board {
	id: string;
	library_id: string;
	name: string;
	columns: BoardColumn[];
	swimlane: string;
	task_count: number;
	created_by: string;
	created_by_name: string;
	created_at: string;
	updated_at: string;
}

export interface Task {
	id: string;
	board_id: string;
	column_id: string;
	position: number;
	title: string;
	description: string;
	priority: 'low' | 'normal' | 'high' | 'urgent';
	labels: string[];
	assignee: BriefUser | null;
	start_date: string | null;
	due_date: string | null;
	links: Record<string, string>;
	checklist: { id: string; text: string; done: boolean }[];
	rev: number;
	archived: boolean;
	comment_count: number;
	created_by: string;
	created_by_name: string;
	updated_by: string;
	updated_by_name: string;
	created_at: string;
	updated_at: string;
	completed_at: string | null;
}

export interface Comment {
	id: string;
	task_id: string;
	author: BriefUser;
	body: string;
	deleted: boolean;
	created_at: string;
	edited_at: string | null;
}

export interface ChangeEvent {
	id: number;
	library_id: string | null;
	type: string;
	payload: Record<string, unknown>;
	actor_id: string | null;
	actor_name?: string;
	created_at: string;
}

export interface Invite {
	id: string;
	code: string;
	note: string;
	role: 'user' | 'admin';
	library_id: string | null;
	library_name: string;
	library_role: Role;
	max_uses: number;
	uses: number;
	status: 'active' | 'exhausted' | 'expired' | 'revoked';
	created_by: BriefUser;
	created_at: string;
	expires_at: string | null;
	revoked_at: string | null;
}

export interface ServerSettings {
	lab_name: string;
	server_name: string;
	description: string;
	accent_color: string;
	registration_mode: RegistrationMode;
	updated_at: string | null;
}

export interface ApiToken {
	id: string;
	name: string;
	prefix: string;
	scopes: string[];
	created_at: string;
	expires_at: string | null;
	last_used_at: string | null;
	revoked_at: string | null;
	user?: BriefUser;
}

export interface Stats {
	users: { total: number; active: number; admins: number };
	libraries: number;
	documents: number;
	folders: number;
	bytes: number;
	threads: number;
	posts: number;
	boards: number;
	tasks: number;
	comments: number;
	locks: number;
	tokens: number;
	invites: { active: number; total: number };
	kinds: { kind: string; count: number }[];
}

export interface AuditEvent {
	id: string;
	action: string;
	resource_type: string;
	resource_id: string;
	detail: Record<string, unknown>;
	ip: string;
	user: BriefUser | null;
	created_at: string;
}


export type InventoryKind = 'strain' | 'plasmid' | 'primer' | 'reagent' | 'sample';
export type InventoryStatus = 'available' | 'low' | 'depleted' | 'quarantine' | 'archived';
export type InventoryQc = 'untested' | 'passed' | 'failed';

export interface InventoryLocation {
	freezer?: string;
	rack?: string;
	box?: string;
	position?: string;
}

export interface InventoryItem {
	id: string;
	library_id: string;
	kind: InventoryKind;
	name: string;
	alias: string;
	description: string;
	organism: string;
	genotype: string;
	sequence: string;
	concentration: number | null;
	concentration_unit: string;
	quantity: number;
	quantity_unit: string;
	location: InventoryLocation;
	status: InventoryStatus;
	qc: InventoryQc;
	tags: string[];
	parent_ids: string[];
	project_id: string;
	doc_id: string;
	created_by: string;
	updated_by: string;
	created_at: string;
	updated_at: string;
}
