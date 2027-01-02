import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { HelpCircle } from 'lucide-react';
import { cn } from '@/lib/utils';

/** Window event dispatched when any InfoPopover or status popover opens, ensuring singleton behavior. */
export const INFO_POPOVER_OPEN_EVENT = 'sc:info-popover-open';

export interface InfoPopoverProps {
  /** Optional heading inside the popover. */
  title?: string;
  /** Concise plain-language explanation revealed on click/keyboard activation. */
  body: string;
  /** UI language for default accessible labels. */
  lang?: 'zh-CN' | 'en';
  /** Accessible label for the trigger button and dialog. */
  ariaLabel?: string;
  /** Optional extra classes on the trigger button. */
  className?: string;
  /** Optional preferred horizontal alignment relative to trigger. */
  align?: 'left' | 'right' | 'center';
  /** Optional data-testid for the trigger button. */
  testId?: string;
}

/**
 * Viewport-clamped singleton contextual help popover:
 * - Uses fixed positioning so scrolling panels never clip it and opening causes 0px layout shift.
 * - Flips upward near the bottom edge and clamps horizontally within a 12px viewport margin.
 * - Coordinates via `sc:info-popover-open` so only one popover stays open at a time.
 * - Escape closes the popover and restores focus to the trigger button.
 */
export function InfoPopover({
  title,
  body,
  lang = 'zh-CN',
  ariaLabel,
  className,
  align = 'right',
  testId,
}: InfoPopoverProps): React.ReactElement {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number }>({ left: -9999, top: -9999 });
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const panelId = useId();

  const resolvedLabel =
    ariaLabel || title || (lang === 'en' ? 'Show explanation' : '查看说明');

  useLayoutEffect(() => {
    if (!open) return;
    const trigger = triggerRef.current;
    const panel = panelRef.current;
    if (!trigger || !panel) return;

    const tr = trigger.getBoundingClientRect();
    const pr = panel.getBoundingClientRect();
    const pad = 12;
    const gap = 6;

    let left =
      align === 'left'
        ? tr.left
        : align === 'center'
          ? tr.left + tr.width / 2 - pr.width / 2
          : tr.right - pr.width;
    left = Math.max(pad, Math.min(left, window.innerWidth - pr.width - pad));

    const below = tr.bottom + gap;
    const above = tr.top - pr.height - gap;
    const top =
      below + pr.height <= window.innerHeight - pad
        ? below
        : above >= pad
          ? above
          : Math.max(pad, window.innerHeight - pr.height - pad);

    setPos({ left, top });
  }, [open, align, title, body]);

  useEffect(() => {
    if (!open) return;

    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (
        rootRef.current &&
        !rootRef.current.contains(target) &&
        (!panelRef.current || !panelRef.current.contains(target))
      ) {
        setOpen(false);
      }
    }

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        setOpen(false);
        triggerRef.current?.focus();
      }
    }

    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== panelId) setOpen(false);
    }

    function onResize() {
      setOpen(false);
    }

    function onScroll(e: Event) {
      if (panelRef.current?.contains(e.target as Node)) return;
      setOpen(false);
    }

    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener(INFO_POPOVER_OPEN_EVENT, onOtherOpen);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, true);

    return () => {
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener(INFO_POPOVER_OPEN_EVENT, onOtherOpen);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll, true);
    };
  }, [open, panelId]);

  function toggle(e: React.MouseEvent) {
    e.stopPropagation();
    const next = !open;
    setOpen(next);
    if (next) {
      window.dispatchEvent(new CustomEvent(INFO_POPOVER_OPEN_EVENT, { detail: panelId }));
    }
  }

  return (
    <span ref={rootRef} className="relative inline-flex items-center align-middle">
      <button
        ref={triggerRef}
        type="button"
        data-info-popover-trigger="true"
        data-testid={testId}
        aria-label={resolvedLabel}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        title={resolvedLabel}
        onClick={toggle}
        className={cn(
          'inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer',
          open && 'bg-accent text-foreground',
          className,
        )}
      >
        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-label={resolvedLabel}
          data-testid={testId ? `${testId}-content` : 'info-popover-content'}
          style={{ left: pos.left, top: pos.top }}
          onClick={e => e.stopPropagation()}
          className="fixed z-50 w-64 max-w-[min(18rem,calc(100vw-24px))] rounded-lg border border-border bg-popover p-2.5 text-left text-[11px] leading-relaxed text-popover-foreground shadow-lg"
        >
          {title && (
            <div className="mb-1 text-xs font-semibold text-foreground">{title}</div>
          )}
          <p className="m-0 whitespace-pre-line text-muted-foreground">{body}</p>
        </div>
      )}
    </span>
  );
}
