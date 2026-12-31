import type { CSSProperties } from 'react';
import { ExternalLinkIcon, XIcon } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { version as studioVersion } from '../package.json';
import { UnitLogo, UnitPlate } from 'slassgear-vi/sg-05';
import { t, type Lang } from './i18n';

// slassgear.com pages for the other units; main.cjs only opens links on that site.
const SLASSGEAR_UNITS = [
  { id: '00', name: 'Magi Dock', zhName: '代理指挥台', color: '#F59E0B', path: '/tools/magi-dock/' },
  { id: '01', name: 'Rift Frame', zhName: '像素角色工坊', color: '#F43F5E', path: '/downloads/#h3-character-studio' },
  { id: '02', name: 'Null Matte', zhName: '序列帧抠图工坊', color: '#22D3EE', path: '/apps/matting/' },
  { id: '03', name: 'Tape Deck', zhName: '本地作曲工坊', color: '#4ADE80', path: '/downloads/#ace-music-studio' },
  { id: '04', name: 'Shot Rail', zhName: '视频导演台', color: '#A855F7', path: '/tools/shot-rail/' },
  { id: '05', name: 'The Silent Cartographer', zhName: '安静制图机', color: '#3B82F6', path: '/', current: true },
  { id: '06', name: 'Beat Cel', zhName: '像素动画节拍台', color: '#F472B6', path: '/apps/cadence/' },
] as const;

export function AboutDialog({
  open,
  onOpenChange,
  lang,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  lang: Lang;
}) {
  const openUnit = (pathSuffix: string) => {
    void window.studio.openSlassgear(pathSuffix).catch(() => undefined);
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="about-dialog" data-testid="about-dialog" showCloseButton={false}>
        <DialogHeader className="about-head">
          <div className="about-head-meta">
            <DialogTitle>
              SG-05 The Silent Cartographer <span className="about-version font-mono">v{studioVersion}</span>
            </DialogTitle>
            <DialogDescription>{t('aboutSubtitle', lang)}</DialogDescription>
          </div>
          <DialogClose asChild>
            <Button size="icon-sm" variant="ghost" aria-label={t('close', lang)}>
              <XIcon />
            </Button>
          </DialogClose>
        </DialogHeader>
        <div className="about-body">
          <UnitPlate lang={lang === 'zh-CN' ? 'zh' : 'en'} />
          <div className="about-dossier">
            <p className="about-engine font-mono">{t('aboutEngine', lang)}</p>
            <p className="about-archive">{t('aboutArchive', lang)}</p>
            <div className="about-tags font-mono">
              <span>FSL-1.1-MIT</span>
              <span>Offline-First</span>
            </div>
            <p className="about-license-note">{t('aboutLicense', lang)}</p>
          </div>
        </div>
        <div className="about-hangar" aria-label={t('aboutSuite', lang)}>
          <div className="about-hangar-grid">
            {SLASSGEAR_UNITS.map(unit => {
              const title = lang === 'zh-CN' ? `${unit.name} · ${unit.zhName}` : unit.name;
              const style = { '--unit-color': unit.color } as CSSProperties;
              const body = (
                <>
                  <UnitLogo id={unit.id} size={24} still />
                  <span className="about-unit-name">
                    <b className="font-mono">SG-{unit.id}</b>
                    <small>{unit.name}</small>
                  </span>
                </>
              );
              if ('current' in unit) {
                return (
                  <div key={unit.id} className="about-unit-chip sg-host current" style={style} aria-current="true" title={title}>
                    {body}
                  </div>
                );
              }
              return (
                <button
                  key={unit.id}
                  type="button"
                  className="about-unit-chip sg-host"
                  style={style}
                  title={`SG-${unit.id} ${title} — slassgear.com`}
                  onClick={() => openUnit(unit.path)}
                >
                  {body}
                  <ExternalLinkIcon className="about-unit-ext" aria-hidden="true" />
                </button>
              );
            })}
          </div>
          <footer className="about-footer font-mono">
            <span>SlassGear · winkidney · FSL-1.1-MIT</span>
            <button type="button" className="about-site-link" onClick={() => openUnit('/')}>
              slassgear.com
            </button>
          </footer>
        </div>
      </DialogContent>
    </Dialog>
  );
}
