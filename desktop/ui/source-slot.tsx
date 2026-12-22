import React from 'react';
import { ImagePlus, X } from 'lucide-react';
import type { Translate } from '@/components/advanced-settings';
import { DropZone } from '@/components/drop-zone';
import { Button } from '@/components/ui/button';
import { NativeSelect } from '@/components/ui/native-select';
import { ARTIFACT_DRAG, artifactName } from './history';
import { assetUrl, type ArtifactRecord } from './types';

interface SourceSlotProps {
  t: Translate;
  label: string;
  hint?: string;
  picture: { path: string; caption: string } | null;
  /** What is being dragged over the window: a file or a picture from the history. */
  armed: boolean;
  settingId: string;
  testId: string;
  onChoose: () => void;
  onRemove: () => void;
  onFiles: (files: File[]) => void;
  onArtifact: (id: string) => void;
  /** Pictures of the project that can be picked without dragging. */
  choices: ArtifactRecord[];
}

export function SourceSlot(props: SourceSlotProps) {
  const { t, label, hint, picture, armed, settingId, testId, onChoose, onRemove, onFiles, onArtifact, choices } = props;
  return (
    <div className="grid gap-1.5 min-w-0 rounded-md" data-setting-id={settingId}>
      <span className="text-sm font-medium">{label}</span>
      <DropZone armed={armed} hint={t('drop.slot')} itemType={ARTIFACT_DRAG} onFiles={onFiles} onItem={onArtifact} className="source-slot" data-testid={testId}>
        {picture ? (
          <>
            <img src={assetUrl(picture.path)} alt="" className="size-14 shrink-0 rounded object-cover checker-bg" />
            <span className="min-w-0 flex-1 text-xs truncate" title={picture.caption}>
              {picture.caption}
            </span>
            <Button size="xs" variant="outline" onClick={onChoose} data-testid={`${testId}-replace`}>
              {t('source.replace')}
            </Button>
            <Button size="icon-xs" variant="ghost" onClick={onRemove} aria-label={`${t('source.remove')}: ${label}`} title={t('source.remove')} data-testid={`${testId}-remove`}>
              <X />
            </Button>
          </>
        ) : (
          <>
            <ImagePlus className="size-5 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 text-xs text-muted-foreground">{t('source.empty')}</span>
            <Button size="xs" variant="outline" onClick={onChoose} data-testid={`${testId}-choose`}>
              {t('source.choose')}
            </Button>
          </>
        )}
      </DropZone>
      {!picture && choices.length > 0 && (
        <NativeSelect size="sm" value="" onChange={e => onArtifact(e.target.value)} aria-label={`${label}: ${t('source.fromHistory')}`} data-testid={`${testId}-pick`}>
          <option value="">{t('source.fromHistory')}</option>
          {choices.map((art, index) => (
            <option key={art.id} value={art.id}>
              {choices.length - index}. {artifactName(t, art)} {art.width}×{art.height}
            </option>
          ))}
        </NativeSelect>
      )}
      {hint && <p className="setting-hint">{hint}</p>}
    </div>
  );
}
