import { Pixels, PixelSvg, type Palette } from './pixel';

// 20x18 SG-05 The Silent Cartographer chamfered micro-cartridge: top-left 45-degree notch, smoked glass
// window, top-right cobalt LED, bottom contact pins, and inside the glass a sharp prism refracting three
// blueprint rays that light one after another (CSS steps() in styles.css, still under prefers-reduced-motion).
export const MICRO_CART_W = 20;
export const MICRO_CART_H = 18;

const MICRO_SHELL = [
  '.....OOOOOOOOOOOOO..',
  '....OHHHBBBBBBBBBBO.',
  '...OHBGGGGGBBBBBBBBO',
  '..OHBBBBBBBBBBBBBBBO',
  '.OHBWWWWWWWWWWWWWBBO',
  '.OHBWSWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBWWWWWWWWWWWWWBBO',
  '.OBBBBBBBBBBBBBBBBBO',
  '..OOBPBPBPBPBPBPBOO.',
  '...OOOOOOOOOOOOOOO..',
  '....................',
];

const MICRO_LED = ['LL'];
// Prism and rays inside the glass window (x 4..16, y 4..13); the rays leave the prism's right face at y 9.
const MICRO_PRISM = ['..K..', '..K..', '.K.K.', '.K.K.', 'K...K', 'KKKKK'];
const MICRO_RAY_UP = ['....RR', '..RR..', 'RR....'];
const MICRO_RAY_MID = ['RRRRRR'];
const MICRO_RAY_DOWN = ['RR....', '..RR..', '....RR'];

export const COBALT = '#3B82F6';
export const COBALT_HI = '#60A5FA';
export const COBALT_DIM = '#1D4ED8';

const CART_PALETTE: Palette = {
  O: 'var(--sg-cart-outline)',
  B: 'var(--sg-cart-body)',
  H: 'var(--sg-cart-hi)',
  G: 'var(--sg-cart-groove)',
  W: 'var(--sg-cart-glass)',
  S: 'var(--sg-cart-sheen)',
  P: 'var(--sg-cart-pin)',
  L: COBALT,
  K: COBALT_HI,
  R: COBALT,
};

// 7-row lowercase pixel font shared across the SlassGear family (g and p fold their tails into the 7 rows).
export const GLYPHS: Record<string, string[]> = {
  a: ['....', '....', '.##.', '...#', '.###', '#..#', '.###'],
  c: ['....', '....', '.###', '#...', '#...', '#...', '.###'],
  e: ['....', '....', '.##.', '#..#', '####', '#...', '.###'],
  g: ['....', '....', '.##.', '#..#', '.###', '...#', '.##.'],
  h: ['#...', '#...', '###.', '#..#', '#..#', '#..#', '#..#'],
  i: ['#', '.', '#', '#', '#', '#', '#'],
  l: ['#.', '#.', '#.', '#.', '#.', '#.', '.#'],
  n: ['....', '....', '###.', '#..#', '#..#', '#..#', '#..#'],
  o: ['....', '....', '.##.', '#..#', '#..#', '#..#', '.##.'],
  p: ['....', '....', '###.', '#..#', '###.', '#...', '#...'],
  r: ['....', '....', '#.##', '##..', '#...', '#...', '#...'],
  s: ['....', '....', '.###', '#...', '.##.', '...#', '###.'],
  t: ['.#.', '.#.', '###', '.#.', '.#.', '.#.', '..#'],
};

export function layoutWordmark(text: string): { letters: { x: number; glyph: string[] }[]; width: number } {
  let x = 0;
  const letters: { x: number; glyph: string[] }[] = [];
  for (const ch of text) {
    if (ch === ' ') {
      x += 2;
      continue;
    }
    const glyph = GLYPHS[ch];
    if (!glyph) continue;
    letters.push({ x, glyph });
    x += glyph[0].length + 1;
  }
  return { letters, width: Math.max(0, x - 1) };
}

export function CartographerCartridge({ scale = 2, label }: { scale?: number; label?: string }) {
  return (
    <PixelSvg w={MICRO_CART_W} h={MICRO_CART_H} scale={scale} label={label} className="sc-cart-svg">
      <Pixels grid={MICRO_SHELL} palette={CART_PALETTE} />
      <Pixels grid={MICRO_LED} palette={CART_PALETTE} x={15} y={2} className="sc-cart-led" />
      <Pixels grid={MICRO_PRISM} palette={CART_PALETTE} x={5} y={6} />
      <Pixels grid={MICRO_RAY_UP} palette={CART_PALETTE} x={10} y={6} className="sc-ray sc-ray-1" />
      <Pixels grid={MICRO_RAY_MID} palette={CART_PALETTE} x={10} y={9} className="sc-ray sc-ray-2" />
      <Pixels grid={MICRO_RAY_DOWN} palette={CART_PALETTE} x={10} y={10} className="sc-ray sc-ray-3" />
    </PixelSvg>
  );
}

export function CartographerWordmark({ scale = 2 }: { scale?: number }) {
  const { letters, width } = layoutWordmark('silent cartographer');
  const totalWidth = width + 1 + 2; // 1px gap + 2x2 cobalt full stop
  return (
    <PixelSvg w={totalWidth} h={7} scale={scale} label="The Silent Cartographer" className="sc-wordmark-svg">
      {letters.map((item, idx) => (
        <Pixels key={idx} grid={item.glyph} palette={{ '#': 'currentColor' }} x={item.x} y={0} />
      ))}
      <Pixels grid={['##', '##']} palette={{ '#': COBALT }} x={width + 1} y={5} />
    </PixelSvg>
  );
}

// 10x9 cartridge for the SlassGear six-unit bar inside the About nameplate.
const MINI_CART = [
  '..OOOOOOO.',
  '.OHBBBBBLO',
  'OHBWWWWBBO',
  'OBBWWWWBBO',
  'OBBWCCWBBO',
  'OBBWCCWBBO',
  'OBBWWWWBBO',
  '.OBPBPBBO.',
  '..OOOOOO..',
];

export function MiniCartridge({ color, scale = 2 }: { color: string; scale?: number }) {
  return (
    <PixelSvg w={10} h={9} scale={scale} className="sg-mini-cart">
      <Pixels
        grid={MINI_CART}
        palette={{
          O: 'var(--sg-cart-outline)',
          B: 'var(--sg-cart-body)',
          H: 'var(--sg-cart-hi)',
          W: 'var(--sg-cart-glass)',
          P: 'var(--sg-cart-pin)',
          L: color,
          C: color,
        }}
      />
    </PixelSvg>
  );
}

export function BrandLockup({ onOpenAbout, aboutLabel }: { onOpenAbout: () => void; aboutLabel: string }) {
  return (
    <div className="brand" data-testid="brand-lockup">
      <div className="brand-mark-group" aria-label="The Silent Cartographer">
        <CartographerCartridge scale={2} />
        <CartographerWordmark scale={2} />
      </div>
      <button
        type="button"
        className="sg-unit-badge"
        data-testid="sg-about-trigger"
        onClick={onOpenAbout}
        aria-label={aboutLabel}
        title={aboutLabel}
        aria-haspopup="dialog"
      >
        [SG-05]
      </button>
    </div>
  );
}
