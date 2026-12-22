import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { ChevronRight, RotateCcw, Search } from 'lucide-react';
import { Collapsible } from 'radix-ui';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { cn } from '@/lib/utils';

export type Translate = (key: string, values?: Record<string, string | number>) => string;
export type Impact = 'quality' | 'speed' | 'size' | 'framing' | 'likeness' | 'style' | 'text' | 'color' | 'edges' | 'repeat' | 'content';

/** One adjustable parameter. Rows, changed counts, resets and search all read these. */
export interface SettingSpec {
  id: string;
  /** Which function of the app it belongs to. */
  scope: string;
  /** Name in the config and the CLI, for people who know it. */
  raw: string;
  /** Advanced group; without one the setting sits among the common choices. */
  group?: string;
  labelKey: string;
  hintKey: string;
  impacts: Impact[];
  /** Extra search words in both languages. */
  keywords?: string;
  defaultValue: unknown;
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
export const isChanged = (spec: SettingSpec, value: unknown) => !same(spec.defaultValue, value);
export const controlId = (id: string) => `setting-${id.replace(/\W/g, '-')}`;

interface SettingRowProps {
  spec: SettingSpec;
  value: unknown;
  t: Translate;
  onReset: () => void;
  error?: string | null;
  errorTestId?: string;
  /** Replaces the standing hint when the current state needs saying. */
  note?: React.ReactNode;
  children: React.ReactNode;
}

export function SettingRow({ spec, value, t, onReset, error, errorTestId, note, children }: SettingRowProps) {
  const changed = isChanged(spec, value);
  return (
    <div className="setting-row" data-setting-id={spec.id} data-changed={changed || undefined}>
      <div className="flex items-center gap-1.5 min-w-0 min-h-6">
        <label htmlFor={controlId(spec.id)} className="text-xs font-medium truncate">
          {t(spec.labelKey)}
        </label>
        {spec.group && <code className="setting-raw">{spec.raw}</code>}
        {changed && (
          <Button
            size="icon-xs"
            variant="ghost"
            className="ml-auto text-[var(--accent-ink)]"
            onClick={onReset}
            title={t('setting.reset')}
            aria-label={`${t('setting.reset')}: ${t(spec.labelKey)}`}
            data-testid={`reset-${spec.id}`}
          >
            <RotateCcw />
          </Button>
        )}
      </div>
      {children}
      {error && (
        <p className="text-[11px] text-destructive m-0 break-words" role="alert" data-testid={errorTestId}>
          {error}
        </p>
      )}
      <p className="setting-hint">
        {note ?? t(spec.hintKey)}
        {spec.group && spec.impacts.length > 0 && (
          <span className="setting-impacts">
            {spec.impacts.map(impact => (
              <span key={impact}>{t(`impact.${impact}`)}</span>
            ))}
          </span>
        )}
      </p>
    </div>
  );
}

export interface AdvancedItem {
  spec: SettingSpec;
  value: unknown;
  row: React.ReactNode;
}

interface AdvancedSettingsProps {
  items: AdvancedItem[];
  groupLabel: (group: string) => string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onReset: (specs: SettingSpec[]) => void;
  onFind: () => void;
  t: Translate;
}

export function AdvancedSettings({ items, groupLabel, open, onOpenChange, onReset, onFind, t }: AdvancedSettingsProps) {
  const groups = useMemo(() => {
    const found = new Map<string, AdvancedItem[]>();
    for (const item of items) {
      const group = item.spec.group ?? '';
      found.set(group, [...(found.get(group) ?? []), item]);
    }
    return [...found];
  }, [items]);
  const changedOf = (list: AdvancedItem[]) => list.filter(item => isChanged(item.spec, item.value)).map(item => item.spec);
  const changed = changedOf(items);
  if (items.length === 0) return null;
  return (
    <Collapsible.Root open={open} onOpenChange={onOpenChange} className="advanced" data-testid="advanced-settings">
      <div className="flex items-center gap-1 min-w-0">
        <Collapsible.Trigger className="advanced-trigger" data-testid="advanced-toggle">
          <ChevronRight className="size-4 shrink-0 transition-transform" />
          <span className="font-medium shrink-0 whitespace-nowrap">{t('advanced.title')}</span>
          {changed.length > 0 ? (
            <span className="changed-count" data-testid="advanced-changed-count">
              {t('advanced.changed', { count: changed.length })}
            </span>
          ) : (
            !open && <span className="truncate text-muted-foreground">{groups.map(([g]) => groupLabel(g)).join(' · ')}</span>
          )}
        </Collapsible.Trigger>
        <Button size="xs" variant="ghost" className="shrink-0" onClick={onFind} title={t('finder.title')} data-testid="open-finder">
          <Search />
          <kbd className="font-mono text-[10px] text-muted-foreground">Ctrl K</kbd>
        </Button>
      </div>
      <Collapsible.Content className="flex flex-col gap-4 pt-2">
        {groups.map(([group, list]) => {
          const groupChanged = changedOf(list);
          return (
            <section key={group} className="flex flex-col gap-2.5 min-w-0" aria-label={groupLabel(group)}>
              <header className="advanced-group">
                <h3>{groupLabel(group)}</h3>
                {groupChanged.length > 0 && (
                  <>
                    <span className="changed-count">{t('advanced.changed', { count: groupChanged.length })}</span>
                    <Button size="xs" variant="ghost" className="ml-auto" onClick={() => onReset(groupChanged)} data-testid={`reset-group-${group}`}>
                      {t('advanced.resetGroup')}
                    </Button>
                  </>
                )}
              </header>
              {list.map(item => (
                <React.Fragment key={item.spec.id}>{item.row}</React.Fragment>
              ))}
            </section>
          );
        })}
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

export interface FinderEntry {
  spec: SettingSpec;
  /** Set when the current choices hide it: what to change first, and which setting that is. */
  blocked?: { note: string; revealId: string };
}

interface SettingsFinderProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  entries: FinderEntry[];
  scope: string;
  scopeLabel: (scope: string) => string;
  groupLabel: (group: string) => string;
  onPick: (id: string, scope: string) => void;
  t: Translate;
}

/** Ctrl+K: find any setting by what it does or by its parameter name, then go straight to it. */
export function SettingsFinder({ open, onOpenChange, entries, scope, scopeLabel, groupLabel, onPick, t }: SettingsFinderProps) {
  const [query, setQuery] = useState('');
  const [cursor, setCursor] = useState(0);
  useEffect(() => {
    if (open) setQuery('');
  }, [open]);
  useEffect(() => setCursor(0), [query, open]);

  const matches = useMemo(() => {
    const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return entries
      .filter(({ spec }) => {
        const text = [
          t(spec.labelKey), t(spec.hintKey), spec.raw, spec.keywords ?? '', scopeLabel(spec.scope),
          spec.group ? groupLabel(spec.group) : '', ...spec.impacts.map(impact => t(`impact.${impact}`)),
        ].join(' ').toLowerCase();
        return words.every(word => text.includes(word));
      })
      .sort((a, b) => Number(b.spec.scope === scope) - Number(a.spec.scope === scope));
  }, [entries, query, scope, t, scopeLabel, groupLabel]);

  const opener = useRef<Element | null>(null);
  const picked = useRef(false);
  const input = useRef<HTMLInputElement | null>(null);
  useLayoutEffect(() => {
    if (!open) return;
    opener.current = document.activeElement;
    picked.current = false;
  }, [open]);
  useEffect(() => {
    // Opened again while still fading out, the dialog does not take the focus by itself.
    if (open) input.current?.focus();
  }, [open]);
  const pick = (entry: FinderEntry | undefined) => {
    if (!entry) return;
    picked.current = true;
    onOpenChange(false);
    onPick(entry.blocked?.revealId ?? entry.spec.id, entry.spec.scope);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="max-w-xl gap-0 p-0 top-[12vh] translate-y-0 grid-rows-[auto_minmax(0,1fr)] max-h-[70vh] overflow-hidden"
        showCloseButton={false}
        data-testid="settings-finder"
        // The chosen setting takes focus; without a choice it goes back to where it was.
        onCloseAutoFocus={e => {
          e.preventDefault();
          if (!picked.current && opener.current instanceof HTMLElement) opener.current.focus();
        }}
      >
        <DialogTitle className="sr-only">{t('finder.title')}</DialogTitle>
        <DialogDescription className="sr-only">{t('finder.placeholder')}</DialogDescription>
        <div className="flex items-center gap-2 px-3 py-2 border-b border-border">
          <Search className="size-4 text-muted-foreground shrink-0" />
          <Input
            ref={input}
            role="combobox"
            aria-expanded
            aria-controls="finder-list"
            aria-activedescendant={matches[cursor] ? `finder-option-${cursor}` : undefined}
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={e => {
              if (e.nativeEvent.isComposing) return;
              if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                const step = e.key === 'ArrowDown' ? 1 : -1;
                setCursor(c => (matches.length ? (c + step + matches.length) % matches.length : 0));
              } else if (e.key === 'Enter') {
                e.preventDefault();
                pick(matches[cursor]);
              }
            }}
            placeholder={t('finder.placeholder')}
            aria-label={t('finder.title')}
            className="border-0 focus-visible:ring-0 bg-transparent dark:bg-transparent"
            data-testid="finder-input"
          />
        </div>
        <ul id="finder-list" role="listbox" className="m-0 p-1.5 list-none overflow-y-auto min-h-0" aria-label={t('finder.title')}>
          {matches.map((entry, index) => {
            const { spec, blocked } = entry;
            return (
              <li key={spec.id} role="presentation">
                <button
                  type="button"
                  id={`finder-option-${index}`}
                  role="option"
                  aria-selected={index === cursor}
                  tabIndex={-1}
                  className="finder-result"
                  data-active={index === cursor}
                  ref={el => {
                    if (index === cursor) el?.scrollIntoView({ block: 'nearest' });
                  }}
                  onMouseMove={() => setCursor(index)}
                  onClick={() => pick(entry)}
                  data-testid={`finder-result-${spec.id}`}
                >
                  <span className="flex items-baseline gap-2 min-w-0">
                    <strong className="font-medium truncate">{t(spec.labelKey)}</strong>
                    <code className="setting-raw">{spec.raw}</code>
                    <span className="ml-auto shrink-0 text-[11px] text-muted-foreground">
                      {scopeLabel(spec.scope)}
                      {spec.group ? ` › ${groupLabel(spec.group)}` : ''}
                    </span>
                  </span>
                  <span className={cn('text-xs text-muted-foreground', blocked && 'text-[var(--alert-ink)]')}>
                    {blocked?.note ?? t(spec.hintKey)}
                  </span>
                </button>
              </li>
            );
          })}
          {matches.length === 0 && <li className="p-4 text-center text-sm text-muted-foreground">{t('finder.empty')}</li>}
        </ul>
      </DialogContent>
    </Dialog>
  );
}

export function useFinderShortcut(onOpen: () => void) {
  useEffect(() => {
    const listener = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        onOpen();
      }
    };
    window.addEventListener('keydown', listener);
    return () => window.removeEventListener('keydown', listener);
  }, [onOpen]);
}

/** Scrolls to a setting, flashes it and focuses its control once it is on screen. */
export function revealSetting(id: string): boolean {
  const row = document.querySelector<HTMLElement>(`[data-setting-id="${CSS.escape(id)}"]`);
  if (!row) return false;
  row.scrollIntoView({ block: 'center' });
  row.dataset.revealed = 'true';
  setTimeout(() => delete row.dataset.revealed, 2200);
  const control = document.getElementById(controlId(id)) ?? row.querySelector<HTMLElement>('input, select, textarea, button');
  control?.focus({ preventScroll: true });
  return true;
}

export function useStoredFlag(key: string): [boolean, (value: boolean) => void] {
  const [flag, setFlag] = useState(() => localStorage.getItem(key) === '1');
  return [
    flag,
    value => {
      localStorage.setItem(key, value ? '1' : '0');
      setFlag(value);
    },
  ];
}
