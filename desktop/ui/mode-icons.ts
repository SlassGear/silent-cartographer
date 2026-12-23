import { Grid2X2, LayoutPanelTop, Maximize2, Palette, PersonStanding, Sparkles, UserSquare2, Wand2, type LucideIcon } from 'lucide-react';
import type { Mode } from './catalog';

export const MODE_ICONS: Record<Mode, LucideIcon> = {
  concept: Sparkles,
  style: Palette,
  sheet: UserSquare2,
  edit: Wand2,
  pose: PersonStanding,
  pixel: Grid2X2,
  ui: LayoutPanelTop,
  upscale: Maximize2,
};
