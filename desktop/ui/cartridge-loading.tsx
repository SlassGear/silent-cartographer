import { UnitLoading } from 'slassgear-vi/sg-05';

// The cartridge goes into its slot and runs while the service starts; when that
// fails it sits half ejected with red LEDs, beside the text that says why.
export function CartridgeLoading({
  state = 'loading',
  label,
  detail,
}: {
  state?: 'loading' | 'failed';
  label: string;
  detail?: string;
}) {
  return (
    <div
      className="sc-loading"
      data-state={state}
      data-testid="cartridge-loading"
      role={state === 'failed' ? 'alert' : 'status'}
    >
      <UnitLoading error={state === 'failed'} />
      <div className="sc-loading-copy">
        <strong className="font-mono">{label}</strong>
        {detail && <small>{detail}</small>}
      </div>
    </div>
  );
}
