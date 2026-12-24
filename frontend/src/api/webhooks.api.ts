import { http } from './http';
import type { GitHubLinkInstallationRequest } from './types/github';

export async function linkGitHubInstallation(payload: GitHubLinkInstallationRequest) {
  const res = await http.post('/webhooks/link', payload);
  return res.data;
}
