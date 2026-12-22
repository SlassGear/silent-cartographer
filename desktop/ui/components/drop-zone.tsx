import React, { useEffect, useRef, useState } from 'react';
import { ArrowDownToLine } from 'lucide-react';
import { cn } from '@/lib/utils';

const carriesFiles = (transfer: DataTransfer | null) => Boolean(transfer && Array.from(transfer.types).includes('Files'));

/**
 * True while files from the system are dragged over the window. Also stops the window from opening a
 * file that lands outside a drop zone; `onMissed` hears about that drop instead.
 */
export function useFileDrag(onMissed: () => void): boolean {
  const [dragging, setDragging] = useState(false);
  const missed = useRef(onMissed);
  missed.current = onMissed;
  useEffect(() => {
    const over = (e: DragEvent) => {
      if (!carriesFiles(e.dataTransfer)) return;
      e.preventDefault();
      setDragging(true);
    };
    const leave = (e: DragEvent) => {
      if (!e.relatedTarget) setDragging(false);
    };
    const drop = (e: DragEvent) => {
      if (!carriesFiles(e.dataTransfer)) return;
      e.preventDefault();
      setDragging(false);
    };
    const unclaimed = (e: DragEvent) => {
      if (carriesFiles(e.dataTransfer)) missed.current();
    };
    window.addEventListener('dragenter', over, true);
    window.addEventListener('dragover', over, true);
    window.addEventListener('dragleave', leave, true);
    window.addEventListener('drop', drop, true);
    window.addEventListener('drop', unclaimed);
    return () => {
      window.removeEventListener('dragenter', over, true);
      window.removeEventListener('dragover', over, true);
      window.removeEventListener('dragleave', leave, true);
      window.removeEventListener('drop', drop, true);
      window.removeEventListener('drop', unclaimed);
    };
  }, []);
  return dragging;
}

interface DropZoneProps extends Omit<React.ComponentProps<'div'>, 'onDrop'> {
  /** Something this zone takes is being dragged somewhere over the window. */
  armed: boolean;
  /** What happens on release. */
  hint: string;
  /** MIME type of an in-app drag this zone also takes. */
  itemType?: string;
  onFiles?: (files: File[]) => void;
  onItem?: (id: string) => void;
}

export function DropZone({ armed, hint, itemType, onFiles, onItem, className, children, ...rest }: DropZoneProps) {
  const [over, setOver] = useState(false);
  const accepts = (transfer: DataTransfer) =>
    Boolean((onFiles && carriesFiles(transfer)) || (onItem && itemType && transfer.types.includes(itemType)));
  return (
    <div
      {...rest}
      className={cn('drop-zone', className)}
      data-drop={armed ? (over ? 'over' : 'armed') : undefined}
      onDragOver={e => {
        if (!accepts(e.dataTransfer)) return;
        e.preventDefault();
        e.stopPropagation();
        e.dataTransfer.dropEffect = 'copy';
        setOver(true);
      }}
      onDragLeave={e => {
        if (!(e.relatedTarget instanceof Node) || !e.currentTarget.contains(e.relatedTarget)) setOver(false);
      }}
      onDrop={e => {
        setOver(false);
        if (!accepts(e.dataTransfer)) return;
        e.preventDefault();
        e.stopPropagation();
        const item = itemType ? e.dataTransfer.getData(itemType) : '';
        if (item && onItem) onItem(item);
        else if (onFiles) onFiles(Array.from(e.dataTransfer.files));
      }}
    >
      {children}
      {armed && (
        <div className="drop-hint" aria-live="polite">
          <span>
            <ArrowDownToLine className="size-3.5" />
            {hint}
          </span>
        </div>
      )}
    </div>
  );
}
