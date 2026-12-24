import { useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import {
  Download,
  Ellipsis,
  KeyRound,
  Link2,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
  UserRound,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { RepositoryResponse } from '@/api/types/repository';
import { toast } from 'sonner';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { IconButton } from '@/components/ui/icon-button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Pill } from '@/components/ui/pill';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { Switch } from '@/components/ui/switch';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import { Banner } from '@/components/patterns/Banner';
import { CodeBlock } from '@/components/patterns/CodeBlock';
import { FormField } from '@/components/patterns/FormField';
import { LoadError } from '@/components/patterns/LoadError';
import { PageHeader } from '@/components/patterns/PageHeader';
import { SidebarLink } from '@/components/patterns/SidebarLink';
import { TabNav } from '@/components/patterns/TabNav';
import { RepositoryCard } from '@/features/repositories/components/RepositoryCard';
import { BeApiTag } from '@/components/patterns/BeApiTag';
import { DangerZone } from '@/components/patterns/DangerZone';
import { EmptyState } from '@/components/patterns/EmptyState';
import { InputWithUnit } from '@/components/patterns/InputWithUnit';
import { ProgressBar } from '@/components/patterns/ProgressBar';
import { StatusLabel } from '@/components/patterns/StatusLabel';
import { LanguageToggle } from '@/i18n/LanguageToggle';
import { cn } from '@/lib/utils';
import { ThemeToggle } from '@/theme/ThemeToggle';

/*
 * Living style guide, dev builds only (route /_ds). It shows what DESIGN.md describes and is
 * written in English: it documents the system for developers and is not a product screen.
 * Strings owned by components still go through i18n, so the language switch shows them changing.
 */

const SAMPLE_REPOSITORY: RepositoryResponse = {
  id: 0,
  workspace_id: 0,
  name: 'ptit-lab/backend',
  git_url: 'https://github.com/ptit-lab/backend',
  branch_name: 'main',
  head_commit_sha: 'a1c9e2f0000000',
  auto_index: true,
  index_status: 'INDEXING',
  created_at: '2026-09-02T00:00:00Z',
  latest_job: {
    id: 0,
    repo_id: 0,
    commit_sha: 'a1c9e2f0000000',
    status: 'PROCESSING',
    progress_pct: 62,
    created_at: '2026-12-10T08:00:00Z',
    updated_at: '2026-12-10T08:05:00Z',
  },
  projects: [{ id: 0, repo_id: 0, path: 'backend/', language: 'python', index_status: 'INDEXED' }],
};

const COLOR_TOKENS = [
  { name: 'bg', use: 'Page background and code blocks', swatch: 'bg-bg' },
  { name: 'surface', use: 'Cards, tables, inputs, header, menus, dialogs', swatch: 'bg-surface' },
  { name: 'surface-header', use: 'Table and card headers', swatch: 'bg-surface-header' },
  { name: 'subtle', use: 'Hover, selected nav, skeleton', swatch: 'bg-subtle' },
  { name: 'border', use: 'Hairlines, outlines, dividers', swatch: 'bg-border' },
  { name: 'fg', use: 'Text, primary button fill', swatch: 'bg-fg' },
  { name: 'muted', use: 'Secondary text, labels, meta, icons', swatch: 'bg-muted' },
  { name: 'accent', use: 'Link hover, focus ring, running jobs, info', swatch: 'bg-accent' },
  { name: 'ok', use: 'Indexed, success', swatch: 'bg-ok' },
  { name: 'warn', use: 'Outdated, needs attention, BE API tag', swatch: 'bg-warn' },
  { name: 'err', use: 'Failed, destructive, field errors', swatch: 'bg-err' },
] as const;

const TYPE_SCALE = [
  { spec: 'Display · 28 / 600 / 1.25', className: 'text-display', sample: 'Lập chỉ mục mã nguồn' },
  { spec: 'H1 · 22 / 600 / 1.3', className: 'text-h1', sample: 'Workspace · Đồng bộ repository' },
  {
    spec: 'H2 · 16 / 600 / 1.4',
    className: 'text-h2',
    sample: 'Indexing history · Lịch sử lập chỉ mục',
  },
  {
    spec: 'Body · 13 / 400 / 1.6',
    className: 'text-body',
    sample:
      'Nhóm các repository GitHub để lập chỉ mục và tìm kiếm cùng nhau. Group GitHub repositories so they are indexed and searched together.',
  },
  {
    spec: 'Small · 12 / 400 / 1.6',
    className: 'text-small text-muted',
    sample: 'Cập nhật 2 phút trước · Updated 2 min ago · a1c9e2f',
  },
  {
    spec: 'Diacritics check',
    className: 'text-h2 font-normal leading-relaxed',
    sample: 'Ặ Ẫ Ỗ Ữ Ự Ẳ Ẽ · nghiêng, tưởng, khuỷu, mướp, đặng',
  },
] as const;

const SPACING = [
  { px: 4, className: 'size-1' },
  { px: 8, className: 'size-2' },
  { px: 12, className: 'size-3' },
  { px: 16, className: 'size-4' },
  { px: 24, className: 'size-6' },
  { px: 40, className: 'size-10' },
  { px: 64, className: 'size-16' },
] as const;

const RADII = [
  { label: '4 chip', className: 'rounded-chip' },
  { label: '6 control', className: 'rounded-control' },
  { label: '8 table', className: 'rounded-table' },
  { label: '10 card', className: 'rounded-card' },
  { label: '12 dialog', className: 'rounded-dialog' },
  { label: 'full', className: 'rounded-full' },
] as const;

const LAYOUT_RULES = [
  [
    'Header',
    'full width, sticky top 0, height 57px, z 30; logo at the left edge · breadcrumb · avatar menu at the right edge (theme, language, sign out inside the menu)',
  ],
  ['Content', 'max-width 1120px, centred, padding 40px 24px 64px (24px 16px 48px below 1024px)'],
  [
    'Settings sidebar',
    'at the left edge of the window; 220px expanded / 40px rail, right divider full height, sticky top 81px; content centred in the rest; below 1024px rail by default, opens as overlay',
  ],
  [
    'Breakpoints',
    '1024px: sidebar becomes a rail · 768px: tables become 2-line lists, breadcrumb keeps the last item',
  ],
  [
    'Radius',
    'inputs and buttons 6px · tables and banners 8px · cards and menus 10px · dialogs 12px',
  ],
  [
    'Elevation',
    'only floating layers have shadow: menu 0 12px 32px /.12, dialog 0 20px 48px /.18, toast 0 8px 24px /.10',
  ],
  [
    'Danger',
    'solid --err button for the final action; --err text for revoke links; danger zone tint color-mix(--err 7%, --surface)',
  ],
  [
    'Feedback',
    'toast bottom-right, max 3, success/info 4s, errors stay; form errors under the field; empty states dashed border + one action',
  ],
  [
    'BE API marker',
    'dashed --warn tag "requires BE API: field" next to any value the backend does not return yet; remove when the API ships',
  ],
  [
    'A11y',
    'focus ring 2px --accent; dialogs trap focus, Esc closes; destructive dialogs use role=alertdialog; icon buttons always have aria-label',
  ],
] as const;

type Scope = 'light' | 'dark';
type TokenValues = Record<Scope, Record<string, string>>;

/** Reads the token values from tokens.css (both themes) so this page never duplicates them. */
function useTokenValues() {
  const lightRef = useRef<HTMLSpanElement>(null);
  const darkRef = useRef<HTMLSpanElement>(null);
  const [values, setValues] = useState<TokenValues>({ light: {}, dark: {} });

  useLayoutEffect(() => {
    const read = (el: HTMLElement | null) => {
      const style = el ? getComputedStyle(el) : null;
      return Object.fromEntries(
        COLOR_TOKENS.map(({ name }) => [name, style?.getPropertyValue(`--${name}`).trim() ?? ''])
      );
    };
    setValues({ light: read(lightRef.current), dark: read(darkRef.current) });
  }, []);

  const probes = (
    <>
      <span ref={lightRef} className="light hidden" />
      <span ref={darkRef} className="dark hidden" />
    </>
  );
  return { values, probes };
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-h2">{title}</h2>
      {children}
    </section>
  );
}

function ThemePanel({ scope, children }: { scope: Scope; children: ReactNode }) {
  return (
    <div
      className={cn(scope, 'flex min-w-0 flex-col gap-6 rounded-table border bg-bg p-6 text-fg')}
    >
      <p className="text-small text-muted">{scope === 'light' ? 'Light' : 'Dark'}</p>
      {children}
    </div>
  );
}

function Group({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-2.5">
      <p className="text-small text-muted">{label}</p>
      {children}
    </div>
  );
}

function Swatch({ className, scope }: { className: string; scope: Scope }) {
  return (
    <span className={cn(scope, 'inline-flex')}>
      <span aria-hidden className={cn('size-5 rounded-chip border', className)} />
    </span>
  );
}

function ComponentsPanel({ scope }: { scope: Scope }) {
  const { t } = useTranslation();
  const id = useId();
  const [autoIndex, setAutoIndex] = useState(true);
  return (
    <ThemePanel scope={scope}>
      <div className="flex flex-wrap gap-2">
        <Button variant="primary">Primary</Button>
        <Button>Secondary</Button>
        <Button variant="ghost">Ghost</Button>
        <Button variant="text-danger">Revoke</Button>
        <Button variant="danger">Delete</Button>
        <Button disabled>Disabled</Button>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${id}-branch`}>Branch</Label>
          <Input id={`${id}-branch`} defaultValue="main" />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`${id}-root`}>Root dir</Label>
          <Input
            id={`${id}-root`}
            defaultValue="../src"
            aria-invalid
            aria-describedby={`${id}-root-err`}
          />
          <span id={`${id}-root-err`} className="text-small text-err">
            Path must be inside the repo
          </span>
        </div>
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        <StatusLabel tone="ok">Indexed</StatusLabel>
        <StatusLabel tone="accent">Indexing</StatusLabel>
        <StatusLabel tone="warn">Outdated</StatusLabel>
        <StatusLabel tone="err">Failed</StatusLabel>
        <StatusLabel tone="none">Not indexed</StatusLabel>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <Switch checked={autoIndex} onCheckedChange={setAutoIndex} aria-label="Auto-index" />
        <Switch defaultChecked={false} aria-label="Auto-index (off)" />
        <Pill>develop</Pill>
        <ProgressBar value={62} label="Indexing progress" />
      </div>
      <Tabs defaultValue="repositories">
        <TabsList aria-label="Example tabs">
          <TabsTrigger value="repositories">Repositories</TabsTrigger>
          <TabsTrigger value="members">Members</TabsTrigger>
          <TabsTrigger value="history">History</TabsTrigger>
        </TabsList>
      </Tabs>
      <Banner tone="neutral">Coming soon: this action is not available in the API yet.</Banner>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-muted">{t('theme.label')}</span>
        <ThemeToggle />
        <span className="text-muted">{t('language.label')}</span>
        <LanguageToggle />
      </div>
    </ThemePanel>
  );
}

function PatternsPanel({ scope }: { scope: Scope }) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <ThemePanel scope={scope}>
      <Group label="Buttons · small, icon, danger">
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm">
            <RefreshCw aria-hidden />
            Re-index
          </Button>
          <Button size="sm" variant="primary">
            <Plus aria-hidden />
            Add
          </Button>
          <IconButton aria-label="Edit">
            <Pencil aria-hidden />
          </IconButton>
          <IconButton aria-label="Delete">
            <Trash2 aria-hidden />
          </IconButton>
          <IconButton aria-label={t('actions.more')}>
            <Ellipsis aria-hidden />
          </IconButton>
        </div>
      </Group>

      <Group label="Select · number with unit · textarea">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Select defaultValue="python">
            <SelectTrigger aria-label="Language">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="python">python</SelectItem>
              <SelectItem value="javascript">javascript</SelectItem>
              <SelectItem value="typescript">typescript</SelectItem>
            </SelectContent>
          </Select>
          <InputWithUnit
            unit="days"
            type="number"
            defaultValue={90}
            aria-label="Expires in (days)"
          />
          <Textarea
            rows={2}
            defaultValue="A short description"
            aria-label="Description"
            className="sm:col-span-2"
          />
        </div>
      </Group>

      <Group label="Badge · pill · BE API marker">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="ok">Indexed</Badge>
          <Badge tone="accent">Indexing · 62%</Badge>
          <Badge tone="err">Failed</Badge>
          <Pill>main</Pill>
          <Pill>Owner</Pill>
          <BeApiTag field="created_at" />
        </div>
      </Group>

      <Group label="Menu · dialogs (open in a portal, so they follow the page theme)">
        <div className="flex flex-wrap items-center gap-2">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <IconButton aria-label={t('actions.more')}>
                <Ellipsis aria-hidden />
              </IconButton>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start">
              <DropdownMenuItem>
                <Download aria-hidden />
                Fetch latest
              </DropdownMenuItem>
              <DropdownMenuItem>
                <Plus aria-hidden />
                Add project
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="danger">
                <Trash2 aria-hidden />
                Delete…
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <Dialog>
            <DialogTrigger asChild>
              <Button size="sm">Open dialog</Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Add repository</DialogTitle>
                <DialogDescription>Track one branch of a GitHub repository.</DialogDescription>
              </DialogHeader>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor={`${id}-url`}>GitHub URL</Label>
                <Input
                  id={`${id}-url`}
                  type="url"
                  defaultValue="https://github.com/ptit-lab/backend"
                />
              </div>
              <DialogFooter>
                <DialogClose asChild>
                  <Button>{t('actions.cancel')}</Button>
                </DialogClose>
                <Button variant="primary">Continue</Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>

          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button size="sm" variant="text-danger">
                Revoke…
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Revoke token “ci-evaluation”?</AlertDialogTitle>
                <AlertDialogDescription>It stops working right away.</AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>{t('actions.cancel')}</AlertDialogCancel>
                <AlertDialogAction>Revoke</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </Group>

      <Group label="Toast · banner">
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            onClick={() =>
              toast.success('Repository added', { description: 'ptit-lab/backend · develop' })
            }
          >
            Success toast
          </Button>
          <Button
            size="sm"
            onClick={() =>
              toast.error('Indexing failed', {
                description: 'ptit-lab/backend · main',
                duration: Infinity,
              })
            }
          >
            Error toast
          </Button>
        </div>
        <Banner
          tone="info"
          icon={<Link2 aria-hidden className="size-4" />}
          actions={
            <Button size="sm" variant="primary">
              Link
            </Button>
          }
        >
          Link installation #58213307 to your account?
        </Banner>
      </Group>

      <Group label="Empty · skeleton · danger zone">
        <EmptyState icon={<KeyRound aria-hidden />} title="No tokens yet" />
        <div className="flex flex-col gap-2 rounded-table border bg-surface p-3.5">
          <Skeleton className="w-2/5" />
          <Skeleton className="w-3/4" />
          <Skeleton className="w-3/5" />
        </div>
        <DangerZone
          title="Delete workspace"
          action={
            <Button size="sm" variant="danger">
              Delete…
            </Button>
          }
        />
      </Group>

      <Group label="Tabs · links, one per route">
        <TabNav
          label="Example"
          items={[
            { to: '/_ds', label: 'Repositories', count: 5 },
            { to: '/_ds/members', label: 'Members' },
            { to: '/_ds/history', label: 'History' },
          ]}
        />
      </Group>

      <Group label="Sidebar · expanded / rail">
        <div className="flex gap-3">
          <nav
            aria-label="Settings example"
            className="flex flex-auto flex-col gap-0.5 border-r pr-3"
          >
            <SidebarLink
              to="/_ds/account"
              icon={<UserRound aria-hidden />}
              label="Account"
              showLabel
            />
            <SidebarLink to="/_ds" icon={<KeyRound aria-hidden />} label="Tokens" showLabel />
          </nav>
          <nav aria-label="Settings rail example" className="flex w-rail flex-col gap-0.5">
            <SidebarLink
              to="/_ds/account"
              icon={<UserRound aria-hidden />}
              label="Account"
              showLabel={false}
            />
            <SidebarLink
              to="/_ds"
              icon={<KeyRound aria-hidden />}
              label="Tokens"
              showLabel={false}
            />
          </nav>
        </div>
      </Group>

      <Group label="Repository card (actions call the API: dev data only)">
        <RepositoryCard repository={SAMPLE_REPOSITORY} />
      </Group>
    </ThemePanel>
  );
}

export function DesignSystemPage() {
  const { values, probes } = useTokenValues();

  return (
    <main className="mx-auto flex max-w-300 flex-col gap-14 px-8 pt-16 pb-24 max-lg:px-4 max-lg:pt-6">
      {probes}
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-small text-muted">source-context / design system · /_ds</p>
          <h1 className="mt-2 text-display">Foundations</h1>
          <p className="mt-2 max-w-160 text-muted">
            Minimal, monospace, token-driven. Every value below lives in src/styles/tokens.css;
            components only use the semantic names, so light and dark share one markup.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ThemeToggle />
          <LanguageToggle />
        </div>
      </header>

      <Section title="Color tokens">
        <Table className="min-w-190">
          <TableHeader>
            <TableRow>
              <TableHead className="w-[18%]">Token</TableHead>
              <TableHead className="w-[42%]">Use for</TableHead>
              <TableHead className="w-[20%]">Light</TableHead>
              <TableHead className="w-[20%]">Dark</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {COLOR_TOKENS.map((token) => (
              <TableRow key={token.name}>
                <TableCell className="font-semibold">--{token.name}</TableCell>
                <TableCell className="text-muted">{token.use}</TableCell>
                {(['light', 'dark'] as const).map((scope) => (
                  <TableCell key={scope}>
                    <span className="inline-flex items-center gap-2">
                      <Swatch className={token.swatch} scope={scope} />
                      {values[scope][token.name]}
                    </span>
                  </TableCell>
                ))}
              </TableRow>
            ))}
            <TableRow>
              <TableCell className="font-semibold">--err-subtle</TableCell>
              <TableCell className="text-muted">
                Danger zone background: color-mix(--err 7%, --surface)
              </TableCell>
              {(['light', 'dark'] as const).map((scope) => (
                <TableCell key={scope}>
                  <span className="inline-flex items-center gap-2">
                    <Swatch className="bg-err-subtle" scope={scope} />
                    derived
                  </span>
                </TableCell>
              ))}
            </TableRow>
          </TableBody>
        </Table>
      </Section>

      <Section title="Type · JetBrains Mono, one family for everything">
        <div className="flex flex-col rounded-table border bg-surface">
          {TYPE_SCALE.map((row) => (
            <div
              key={row.spec}
              className="flex flex-wrap items-baseline gap-x-8 gap-y-2 border-b p-5 last:border-b-0"
            >
              <span className="flex-[0_0_180px] text-small text-muted">{row.spec}</span>
              <span className={cn('flex-[1_1_480px]', row.className)}>{row.sample}</span>
            </div>
          ))}
        </div>
      </Section>

      <Section title="Space & shape">
        <div className="flex flex-wrap items-end gap-6 rounded-table border bg-surface p-5">
          {SPACING.map((space) => (
            <div
              key={space.px}
              className="flex flex-col items-center gap-1.5 text-small text-muted"
            >
              <span className={cn('bg-fg', space.className)} />
              {space.px}
            </div>
          ))}
          <span className="w-px self-stretch bg-border" />
          {RADII.map((radius) => (
            <div
              key={radius.label}
              className="flex flex-col items-center gap-1.5 text-small text-muted"
            >
              <span className={cn('size-12 border border-fg', radius.className)} />
              {radius.label}
            </div>
          ))}
        </div>
      </Section>

      <Section title="Components · light and dark">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ComponentsPanel scope="light" />
          <ComponentsPanel scope="dark" />
        </div>
      </Section>

      <Section title="Patterns · light and dark">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <PatternsPanel scope="light" />
          <PatternsPanel scope="dark" />
        </div>
      </Section>

      <Section title="Page patterns">
        <div className="flex flex-col gap-6 rounded-table border bg-surface p-6">
          <PageHeader
            title="Page title"
            description="One H1 per page, an optional description, meta and actions on the right."
            meta={<BeApiTag field="created_at" />}
            actions={<Button variant="primary">Primary action</Button>}
          />
          <FormField label="Field label" hint="Hint below the field." error="required">
            {(control) => <Input {...control} defaultValue="Invalid value" />}
          </FormField>
          <LoadError title="Could not load workspaces" onRetry={() => undefined} />
          <CodeBlock copy="uvx source-context-mcp config show" />
        </div>
      </Section>

      <Section title="Layout & rules">
        <Table>
          <TableBody>
            {LAYOUT_RULES.map(([name, rule]) => (
              <TableRow key={name}>
                <TableCell className="w-[22%] font-semibold">{name}</TableCell>
                <TableCell className="text-muted">{rule}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
    </main>
  );
}
