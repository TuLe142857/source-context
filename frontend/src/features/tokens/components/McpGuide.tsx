import { useState, type ReactNode } from 'react';
import { ExternalLink, Info } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { CodeBlock } from '@/components/patterns/CodeBlock';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';

type Agent = 'claude' | 'antigravity' | 'codex';
type Scope = 'global' | 'project' | 'local';

const ADD = 'source-context-mcp -- uvx source-context-mcp run';
const JSON_CONFIG = `{
  "mcpServers": {
    "source-context-mcp": {
      "command": "uvx",
      "args": ["source-context-mcp", "run"]
    }
  }
}`;
const CLAUDE_JSON = `{
  "mcpServers": {
    "source-context-mcp": {
      "type": "stdio",
      "command": "uvx",
      "args": ["source-context-mcp", "run"]
    }
  }
}`;
const TOML_CONFIG = `[mcp_servers.source-context-mcp]
command = "uvx"
args = ["source-context-mcp", "run"]`;
const exclude = (file: string) => `echo "${file}" >> .git/info/exclude`;

interface Setup {
  where: string;
  blocks: { label: string; code: string }[];
  notes: string[];
}

/** Commands per agent × scope (canvas: Tokens · step 3). */
function setupFor(agent: Agent, scope: Scope, g: (key: string) => string): Setup {
  const table: Record<Agent, Record<Scope, Setup>> = {
    claude: {
      global: {
        where: g('where.claudeGlobal'),
        blocks: [{ label: g('terminal'), code: `claude mcp add --scope user ${ADD}` }],
        notes: [g('notes.checkClaude')],
      },
      project: {
        where: '.mcp.json',
        blocks: [
          { label: g('terminalRoot'), code: `claude mcp add --scope project ${ADD}` },
          { label: `${g('generated')} · .mcp.json`, code: CLAUDE_JSON },
        ],
        notes: [g('notes.approve'), g('notes.noToken')],
      },
      local: {
        where: g('where.claudeLocal'),
        blocks: [{ label: g('terminalRoot'), code: `claude mcp add ${ADD}` }],
        notes: [g('notes.localDefault'), g('notes.checkClaude')],
      },
    },
    antigravity: {
      global: {
        where: '~/.gemini/config/mcp_config.json',
        blocks: [
          { label: `${g('terminal')} · Antigravity CLI`, code: `agy mcp add ${ADD}` },
          { label: `${g('orFile')} · ~/.gemini/config/mcp_config.json`, code: JSON_CONFIG },
        ],
        notes: [g('notes.antigravityUi')],
      },
      project: {
        where: '.agents/mcp_config.json',
        blocks: [{ label: '.agents/mcp_config.json', code: JSON_CONFIG }],
        notes: [g('notes.antigravityWorkspace'), g('notes.noToken')],
      },
      local: {
        where: g('where.antigravityLocal'),
        blocks: [
          { label: '.agents/mcp_config.json', code: JSON_CONFIG },
          { label: g('exclude'), code: exclude('.agents/mcp_config.json') },
        ],
        notes: [g('notes.exclude')],
      },
    },
    codex: {
      global: {
        where: g('where.codexGlobal'),
        blocks: [
          { label: g('terminal'), code: `codex mcp add ${ADD}` },
          { label: `${g('orFile')} · ~/.codex/config.toml`, code: TOML_CONFIG },
        ],
        notes: [g('notes.checkCodex')],
      },
      project: {
        where: '.codex/config.toml',
        blocks: [{ label: '.codex/config.toml', code: TOML_CONFIG }],
        notes: [g('notes.trust'), g('notes.noToken')],
      },
      local: {
        where: g('where.codexLocal'),
        blocks: [
          { label: '.codex/config.toml', code: TOML_CONFIG },
          { label: g('exclude'), code: exclude('.codex/config.toml') },
        ],
        notes: [g('notes.exclude'), g('notes.trust')],
      },
    },
  };
  return table[agent][scope];
}

/** The MCP server URL of this deployment: the API base with /api/v1 replaced by /mcp/v1. */
function mcpServerUrl(): string {
  const base = import.meta.env.VITE_API_BASE_URL ?? '';
  return base.replace(/\/api\/v1\/?$/, '/mcp/v1');
}

function Step({
  n,
  title,
  description,
  children,
}: {
  n: number;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <li className="flex gap-4">
      <span
        aria-hidden
        className="inline-flex size-6 flex-none items-center justify-center rounded-full border text-small font-semibold"
      >
        {n}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <div>
          <p className="font-semibold">{title}</p>
          <p className="text-muted">{description}</p>
        </div>
        {children}
      </div>
    </li>
  );
}

/** "Connect a coding agent" guide on the Tokens page (canvas: Tokens). */
export function McpGuide() {
  const { t } = useTranslation('settings');
  const [agent, setAgent] = useState<Agent>('claude');
  const [scope, setScope] = useState<Scope>('global');
  // Keys are built from the tables above; all exist under `settings:guide.*`.
  const setup = setupFor(agent, scope, (key) => t(`guide.${key}` as 'guide.title'));
  const serverUrl = mcpServerUrl();
  const configCommands = [
    `uvx source-context-mcp config set server-url ${serverUrl}`,
    'uvx source-context-mcp config set token',
    'uvx source-context-mcp config show',
  ];

  return (
    <section
      aria-labelledby="mcp-guide"
      className="flex flex-col gap-5 rounded-card border bg-surface p-6 max-md:p-4"
    >
      <div>
        <h2 id="mcp-guide" className="text-h2">
          {t('guide.title')}
        </h2>
        <p className="mt-1 text-muted">{t('guide.subtitle')}</p>
      </div>
      <ol className="flex flex-col gap-6">
        <Step n={1} title={t('guide.s1')} description={t('guide.s1d')}>
          <a
            href="https://docs.astral.sh/uv/getting-started/installation/"
            target="_blank"
            rel="noreferrer"
            className="inline-flex w-fit items-center gap-1.5 underline underline-offset-3 hover:text-accent"
          >
            {t('guide.uvLink')}
            <ExternalLink aria-hidden className="size-3.5" />
          </a>
        </Step>
        <Step n={2} title={t('guide.s2')} description={t('guide.s2d')}>
          <CodeBlock copy={configCommands.join('\n')}>
            {configCommands[0]}
            {'\n'}
            {configCommands[1]} <span className="text-muted"># {t('guide.pasteToken')}</span>
            {'\n'}
            {configCommands[2]} <span className="text-muted"># {t('guide.check')}</span>
          </CodeBlock>
        </Step>
        <Step n={3} title={t('guide.s3')} description={t('guide.s3d')}>
          <Tabs value={agent} onValueChange={(value) => setAgent(value as Agent)} className="gap-4">
            <TabsList aria-label={t('guide.agent')}>
              <TabsTrigger value="claude">Claude Code</TabsTrigger>
              <TabsTrigger value="antigravity">Antigravity</TabsTrigger>
              <TabsTrigger value="codex">Codex</TabsTrigger>
            </TabsList>
            {(['claude', 'antigravity', 'codex'] as const).map((value) => (
              <TabsContent key={value} value={value} className="flex flex-col gap-4">
                <div className="flex max-w-80 flex-col gap-1.5">
                  <label htmlFor="mcp-scope" className="font-medium">
                    {t('guide.scope')}
                  </label>
                  <Select value={scope} onValueChange={(value) => setScope(value as Scope)}>
                    <SelectTrigger id="mcp-scope">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="global">{t('guide.scopes.global')}</SelectItem>
                      <SelectItem value="project">{t('guide.scopes.project')}</SelectItem>
                      <SelectItem value="local">{t('guide.scopes.local')}</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div className="flex flex-col gap-0.5 text-small">
                  <span className="text-muted">{t(`guide.scopeHelp.${scope}`)}</span>
                  <span>
                    {t('guide.savedAt')} <code className="font-semibold">{setup.where}</code>
                  </span>
                </div>
                {setup.blocks.map((block) => (
                  <CodeBlock key={block.label} label={block.label} copy={block.code} />
                ))}
                <ul className="flex flex-col gap-1.5">
                  {setup.notes.map((note) => (
                    <li key={note} className="flex gap-2 text-small text-muted">
                      <Info aria-hidden className="mt-0.5 size-3.5 flex-none" />
                      <span>{note}</span>
                    </li>
                  ))}
                </ul>
              </TabsContent>
            ))}
          </Tabs>
        </Step>
      </ol>
      <div className="flex flex-col gap-2 text-small text-muted">
        <p>{t('guide.optional')}</p>
        <CodeBlock copy="uvx source-context-mcp map set --workspace-id <workspace-id> --repository-id <repository-id>" />
      </div>
    </section>
  );
}
