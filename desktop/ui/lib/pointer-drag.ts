import type React from 'react';

interface PointerDragHandlers {
  move: (event: PointerEvent) => void;
  /** Pointer released: the only moment a drag may save. */
  commit: () => void;
  /** Escape, or the system took the pointer away. */
  cancel: () => void;
}

/** Follows one pointer until release. Listens on the window so a drag survives leaving its element. Returns a way to let go. */
export function startPointerDrag(event: React.PointerEvent, handlers: PointerDragHandlers): () => void {
  if (event.button !== 0) return () => {};
  const { pointerId } = event;
  const finish = (action: () => void) => {
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    window.removeEventListener('pointercancel', onCancel);
    window.removeEventListener('keydown', onKey, true);
    action();
  };
  const onMove = (e: PointerEvent) => {
    if (e.pointerId === pointerId) handlers.move(e);
  };
  const onUp = (e: PointerEvent) => {
    if (e.pointerId === pointerId) finish(handlers.commit);
  };
  const onCancel = (e: PointerEvent) => {
    if (e.pointerId === pointerId) finish(handlers.cancel);
  };
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== 'Escape') return;
    e.preventDefault();
    e.stopPropagation();
    finish(handlers.cancel);
  };
  window.addEventListener('pointermove', onMove);
  window.addEventListener('pointerup', onUp);
  window.addEventListener('pointercancel', onCancel);
  window.addEventListener('keydown', onKey, true);
  return () => finish(() => {});
}
