/** GET /github/installation: the GitHub App the backend is configured with. */
export interface GitHubInstallationInfo {
  app_id: string;
  app_name: string;
  /** Install page of the App, with the `state` that links the installation to the current user. */
  installation_url: string;
}
