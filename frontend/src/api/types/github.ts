import type { Schemas } from './schema';

export type GitHubStatusResponse = Schemas['GitHubStatusResponse'];
export type GitHubLinkInstallationRequest = Schemas['GitHubLinkInstallationRequest'];

/** GET /github/installation: the configured App and its install URL (with the linking `state`). */
export type GitHubInstallationInfo = Schemas['GitHubInstallationInfoResponse'];
