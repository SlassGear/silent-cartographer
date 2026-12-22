import type { CSSProperties } from 'react';
import { ExternalLinkIcon, XIcon } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { version as studioVersion } from '../package.json';
import unitSprite from '../branding/source/sg-05-unit-64.png';
import { COBALT, MiniCartridge } from './brand';
import { t, type Lang } from './i18n';

// slassgear.com pages for the other units; main.cjs only opens links on that site.
const SLASSGEAR_UNITS = [
  { code: 'SG-00', name: 'Magi Dock', zhName: '代理指挥台', color: '#F59E0B', path: '/tools/magi-dock/' },
  { code: 'SG-01', name: 'Rift Frame', zhName: '像素角色工坊', color: '#F43F5E', path: '/downloads/#h3-character-studio' },
  { code: 'SG-02', name: 'Null Matte', zhName: '序列帧抠图工坊', color: '#22D3EE', path: '/apps/matting/' },
  { code: 'SG-03', name: 'Tape Deck', zhName: '本地作曲工坊', color: '#4ADE80', path: '/downloads/#ace-music-studio' },
  { code: 'SG-04', name: 'Shot Rail', zhName: '视频导演台', color: '#A855F7', path: '/tools/shot-rail/' },
  { code: 'SG-05', name: 'The Silent Cartographer', zhName: '安静制图机', color: COBALT, path: '/', current: true },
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
            <span className="about-eyebrow">SLASSGEAR // UNIT NAMEPLATE</span>
            <DialogTitle>SG-05 The Silent Cartographer</DialogTitle>
            <DialogDescription>{t('aboutSubtitle', lang)}</DialogDescription>
          </div>
          <DialogClose asChild>
            <Button size="icon-sm" variant="ghost" aria-label={t('close', lang)}>
              <XIcon />
            </Button>
          </DialogClose>
        </DialogHeader>
        <div className="about-body">
          <div className="about-bay" aria-hidden="true">
            <span className="about-bay-code">[SG-05]</span>
            <img
              src={unitSprite}
              width={128}
              height={128}
              alt="SG-05 The Silent Cartographer unit sprite"
              className="about-unit-sprite"
              data-testid="about-unit-sprite"
            />
            <span className="about-bay-spec">64×64 · 2× NN</span>
          </div>
          <div className="about-dossier">
            <div className="about-title-row">
              <strong>The Silent Cartographer</strong>
              <span className="about-version font-mono">v{studioVersion}</span>
            </div>
            <p className="about-engine font-mono">{t('aboutEngine', lang)}</p>
            <p className="about-archive">{t('aboutArchive', lang)}</p>
            <div className="about-tags font-mono">
              <span>MIT</span>
              <span>Offline-First</span>
              <span>#3B82F6</span>
            </div>
          </div>
        </div>
        <div className="about-hangar" aria-label={t('aboutSuite', lang)}>
          <div className="about-hangar-grid">
            {SLASSGEAR_UNITS.map(unit => {
              const title = lang === 'zh-CN' ? `${unit.name} · ${unit.zhName}` : unit.name;
              const style = { '--unit-color': unit.color } as CSSProperties;
              const body = (
                <>
                  <MiniCartridge color={unit.color} scale={2} />
                  <span>
                    <b className="font-mono">{unit.code}</b>
                    <small>{unit.name}</small>
                  </span>
                </>
              );
              if ('current' in unit) {
                return (
                  <div key={unit.code} className="about-unit-chip current" style={style} aria-current="true" title={title}>
                    {body}
                  </div>
                );
              }
              return (
                <button
                  key={unit.code}
                  type="button"
                  className="about-unit-chip"
                  style={style}
                  title={`${unit.code} ${title} — slassgear.com`}
                  onClick={() => openUnit(unit.path)}
                >
                  {body}
                  <ExternalLinkIcon className="about-unit-ext" aria-hidden="true" />
                </button>
              );
            })}
          </div>
          <footer className="about-footer font-mono">
            <span>SlassGear · winkidney · MIT</span>
            <button type="button" className="about-site-link" onClick={() => openUnit('/')}>
              slassgear.com
            </button>
          </footer>
        </div>
      </DialogContent>
    </Dialog>
  );
}
