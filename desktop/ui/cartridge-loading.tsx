import { Pixels, PixelSvg, type Palette } from './pixel';
import { COBALT, COBALT_DIM, COBALT_HI } from './brand';

// Plan A cartridge insertion loading animation (32x38 grid), timed in styles.css:
// Beat 1 (0-20%): the chamfered SG-05 cartridge drops into the dark-steel slot in steps(4).
// Beat 2 (25-45%): three cobalt signal LEDs light one after another.
// Beat 3 (50-100%): the prism refracts its three blueprint rays one by one, then the scanned contour appears.
// Failed or disconnected: the cartridge pops up half a notch (-3px) and the LEDs slow-blink red.
// prefers-reduced-motion shows the final frame without motion.
const LOAD_W = 32;
const LOAD_H = 38;

const CART_BODY = [
  '.......OOOOOOOOOOOOOOOOOOOOO....',
  '......OHHHHHBBBBBBBBBBBBBBBBO...',
  '.....OHHBBBGGGGGGGBBKKKKKKKKBO..',
  '....OHBBBBGGGGGGGGBBKWWWWWWKBO..',
  '...OHBBBBBGGGGGGGBBBKWWWWWWKBO..',
  '..OHBBBBBBBBBBBBBBBBKKKKKKKKBO..',
  '.OHBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OHBWSWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBWWWWWWWWWWWWWWWWWWWWWWWBBO..',
  '.OBBGGGWWWWWWWWWWWWWBBBBBBBBBO..',
  '.OBBGHGGWWWWWWWWWWWBBKKKKKKKKO..',
  '.OBBGGGGWWWWWWWWWWBBNWWWWWWWNBO.',
  '.OBBGGGWWWWWWWWWWWBBNWWWWWWWNBO.',
  '.OBBBBBBBBBBBBBBBBBBNWWWWWWWNBO.',
  '.OBBBBBBBBBBBBBBBBBBKKKKKKKKBBO.',
  '..OOBBPPBPPBPPBPPBPPBPPBPPBBOO..',
  '...OOBPPBPPBPPBPPBPPBPPBPPBOO...',
  '....OOOOOOOOOOOOOOOOOOOOOOOO....',
];

// "05" stamp filling the bottom-right plate (cols 21..27, rows 23..25).
const STAMP_05 = ['NNN..NN', 'N.N..N.', 'NNN.NN.'];

// One LED in the top-right recess (recess interior: cols 21..26, rows 3..4).
const LED_BAR = ['L', 'L'];

// Inside the smoked glass window (cols 4..26, rows 6..20): a prism on the left refracts three rays to the
// right; below them the scanned terrain contour.
const PRISM = ['...K...', '...K...', '..K.K..', '..K.K..', '.K...K.', '.K...K.', 'KKKKKKK'];
const RAY_UP = ['.........RRR', '......RRR...', '...RRR......', 'RRR.........'];
const RAY_MID = ['RRRRRRRRRRRR'];
const RAY_DOWN = ['RRR.........', '...RRR......', '......RRR...', '.........RRR'];
const CONTOUR = ['..DDD......DDDD.....', 'DD...DD..DD....DD.DD', '.......DD.........D.'];

const DOCK_SLOT = [
  'OOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOO',
  'OHHHHHHHHHHHHHHHHHHHHHHHHHHHHHHO',
  'OBBDDDDDDDDDDDDDDDDDDDDDDDDDDBBO',
  'OBBDDDDDDDDDDDDDDDDDDDDDDDDDDBBO',
  'OBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBO',
  'OOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOO',
];

const PALETTE: Palette = {
  O: 'var(--sg-cart-outline)',
  B: 'var(--sg-cart-body)',
  H: 'var(--sg-cart-hi)',
  G: 'var(--sg-cart-groove)',
  K: 'var(--sg-cart-recess)',
  W: 'var(--sg-cart-glass)',
  S: 'var(--sg-cart-sheen)',
  P: 'var(--sg-cart-pin)',
  N: 'var(--sg-cart-stamp)',
  D: 'var(--sg-slot-well)',
};

const SIGNAL: Palette = {
  L: COBALT,
  K: COBALT_HI,
  R: COBALT,
  D: COBALT_DIM,
};

export function CartridgeLoading({
  state = 'loading',
  label,
  detail,
  scale = 3,
}: {
  state?: 'loading' | 'failed';
  label: string;
  detail?: string;
  scale?: number;
}) {
  return (
    <div
      className="sc-loading"
      data-state={state}
      data-testid="cartridge-loading"
      role={state === 'failed' ? 'alert' : 'status'}
    >
      <PixelSvg w={LOAD_W} h={LOAD_H} scale={scale} label={label} className="sc-loading-svg">
        <g transform="translate(0 4)">
          <g className="sc-load-cart">
            <Pixels grid={CART_BODY} palette={PALETTE} />
            <Pixels grid={STAMP_05} palette={{ N: 'var(--sg-cart-pin)' }} x={21} y={23} />
            <Pixels grid={LED_BAR} palette={SIGNAL} x={21} y={3} className="sc-led sc-led-1" />
            <Pixels grid={LED_BAR} palette={SIGNAL} x={23} y={3} className="sc-led sc-led-2" />
            <Pixels grid={LED_BAR} palette={SIGNAL} x={25} y={3} className="sc-led sc-led-3" />
            <Pixels grid={PRISM} palette={SIGNAL} x={5} y={7} className="sc-load-prism" />
            <Pixels grid={RAY_UP} palette={SIGNAL} x={13} y={7} className="sc-load-ray sc-load-ray-1" />
            <Pixels grid={RAY_MID} palette={SIGNAL} x={13} y={10} className="sc-load-ray sc-load-ray-2" />
            <Pixels grid={RAY_DOWN} palette={SIGNAL} x={13} y={10} className="sc-load-ray sc-load-ray-3" />
            <Pixels grid={CONTOUR} palette={SIGNAL} x={5} y={16} className="sc-load-contour" />
          </g>
        </g>
        <Pixels grid={DOCK_SLOT} palette={PALETTE} x={0} y={32} className="sc-dock-slot" />
      </PixelSvg>
      <div className="sc-loading-copy">
        <strong className="font-mono">{label}</strong>
        {detail && <small>{detail}</small>}
      </div>
    </div>
  );
}
