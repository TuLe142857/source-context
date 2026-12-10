import type { Schemas } from './schema';

export type GitHubStatusResponse = Schemas['GitHubStatusResponse'];
export type GitHubLinkInstallationRequest = Schemas['GitHubLinkInstallationRequest'];

/**
 * requires BE API: GET /github/installation (plans/frontend_rewrite_requirements.md §10).
 * The route is not in openapi.json yet, so this one type is written by hand; replace it with the
 * generated schema as soon as the backend ships the route.
 */
export interface GitHubInstallationInfo {
  app_id: string;
  app_name: string;
  /** Install page of the App, with the `state` that links the installation to the current user. */
  installation_url: string;
}
