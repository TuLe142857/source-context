/**
 * MOCK DATA for values the backend does not return yet (listed in frontend/README.md §9,
 * "Backend còn thiếu"). This is the only place such values are made up. Every screen that shows one also shows
 * <BeApiTag field="…"> next to it. Delete each function as soon as the API returns the field.
 *
 * Values are derived from the id so they stay the same between renders.
 */

const DAY = 86_400_000;

function seed(id: number): number {
  return Math.abs(Math.sin(id * 9301 + 49297)) % 1;
}

export type MockIndexSummary =
  | { kind: 'indexing'; done: number; total: number }
  | { kind: 'indexed' }
  | { kind: 'outdated'; count: number }
  | { kind: 'failed'; count: number };

/** requires BE API: repo_count, member_count, index summary, updated_at (WorkspaceResponse). */
export function mockWorkspaceSummary(workspaceId: number): {
  repoCount: number;
  memberCount: number;
  index: MockIndexSummary;
  updatedAt: string;
} {
  const s = seed(workspaceId);
  const repoCount = 1 + Math.floor(s * 6);
  const kinds: MockIndexSummary[] = [
    { kind: 'indexed' },
    { kind: 'indexing', done: Math.max(0, repoCount - 1), total: repoCount },
    { kind: 'outdated', count: 1 },
    { kind: 'failed', count: 1 },
  ];
  return {
    repoCount,
    memberCount: 1 + Math.floor(s * 5),
    index: kinds[workspaceId % kinds.length],
    updatedAt: new Date(Date.now() - Math.floor(s * 5 * DAY)).toISOString(),
  };
}

/** requires BE API: created_at (WorkspaceResponse). */
export function mockWorkspaceCreatedAt(workspaceId: number): string {
  return new Date(Date.now() - (30 + Math.floor(seed(workspaceId) * 300)) * DAY).toISOString();
}

/** requires BE API: created_at (PATResponse). */
export function mockTokenCreatedAt(tokenId: number): string {
  return new Date(Date.now() - (1 + Math.floor(seed(tokenId) * 120)) * DAY).toISOString();
}

/**
 * requires BE API: account_type, repository_count, connected_at and last_event_at of the GitHub App
 * connection (GitHubStatusResponse has only is_connected, github_username, github_installation_id,
 * manage_url).
 */
export function mockGitHubConnection(): {
  accountType: 'personal';
  repositoryCount: number;
  connectedAt: string;
  lastEventAt: string;
} {
  const now = Date.now();
  return {
    accountType: 'personal',
    repositoryCount: 4,
    connectedAt: new Date(now - 99 * DAY).toISOString(),
    lastEventAt: new Date(now - 12 * 60_000).toISOString(),
  };
}
