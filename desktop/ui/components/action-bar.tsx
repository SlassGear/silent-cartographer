import React from 'react';
import { ArrowRight, CircleAlert } from 'lucide-react';
import { Button } from '@/components/ui/button';

interface ActionBarProps {
  /** Plain words for what the main button will do with the current choices. */
  summary: React.ReactNode;
  /** Why the main button cannot run, with the step that fixes it. */
  blocked?: { reason: string; action?: string; onAction?: () => void } | null;
  /** Progress or the result of the last run. */
  status?: React.ReactNode;
  children: React.ReactNode;
}

/** Stays at the bottom of the window, so the next step never scrolls away behind the settings. */
export function ActionBar({ summary, blocked, status, children }: ActionBarProps) {
  return (
    <section className="action-bar" data-testid="action-bar">
      {status}
      {blocked ? (
        <div className="flex items-center gap-2 text-xs min-w-0" data-testid="action-blocked" role="status">
          <CircleAlert className="size-4 shrink-0 text-[var(--alert-ink)]" />
          <span className="min-w-0 flex-1">{blocked.reason}</span>
          {blocked.action && (
            <Button size="xs" variant="secondary" onClick={blocked.onAction} data-testid="action-unblock">
              {blocked.action}
              <ArrowRight />
            </Button>
          )}
        </div>
      ) : (
        <p className="m-0 text-xs text-muted-foreground break-words" data-testid="action-summary">
          {summary}
        </p>
      )}
      <div className="action-buttons">{children}</div>
    </section>
  );
}
