import React from 'react';
import { Check, SlidersHorizontal, X } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import type { Lang } from './i18n';
import { assetUrl, type StrengthSweepResult } from './types';

export interface StrengthStripViewProps {
  lang: Lang;
  result: StrengthSweepResult;
  activeStrength?: number;
  onPickStrength: (strength: number) => void;
  onClose: () => void;
}

export const StrengthStripView: React.FC<StrengthStripViewProps> = ({
  lang,
  result,
  activeStrength,
  onPickStrength,
  onClose,
}) => {
  const zh = lang === 'zh-CN';
  const loraName = result.lora.display_name || result.lora.filename;

  return (
    <Card size="sm" data-testid="strength-strip-view">
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 flex-wrap min-w-0">
            <SlidersHorizontal className="w-4 h-4 shrink-0 text-primary" />
            <CardTitle className="text-sm truncate">
              {zh ? '强度四连对比' : '4-Tile Strength Strip'}: {loraName}
            </CardTitle>
            <Badge variant="outline" className="text-[10px]">
              {zh ? '种子' : 'Seed'} {result.seed}
            </Badge>
            <Badge variant="secondary" className="text-[10px]">
              {zh ? '点击任意画格即可锁定该强度' : 'Click any tile to lock its strength'}
            </Badge>
          </div>
          <Button
            type="button"
            size="icon-xs"
            variant="ghost"
            onClick={onClose}
            aria-label={zh ? '关闭' : 'Close'}
            data-testid="strength-strip-close"
          >
            <X className="w-3.5 h-3.5" />
          </Button>
        </div>
        {result.prompt_used && (
          <CardDescription className="text-[11px] truncate" title={result.prompt_used}>
            {zh ? '测试提示词：' : 'Prompt: '}
            {result.prompt_used}
          </CardDescription>
        )}
      </CardHeader>

      <CardContent className="grid grid-cols-2 lg:grid-cols-4 gap-2.5">
        {result.items.map(item => {
          const score = item.artifact.qa?.total_score;
          const grade = item.artifact.qa?.grade;
          const isBaseline = item.strength <= 0;
          const isActive =
            typeof activeStrength === 'number' && Math.abs(activeStrength - item.strength) < 0.015;

          return (
            <button
              key={item.strength}
              type="button"
              onClick={() => onPickStrength(item.strength)}
              data-testid={`strength-tile-${item.strength}`}
              className={`group text-left rounded-lg border p-2 flex flex-col gap-1.5 transition bg-muted/20 hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                isActive ? 'border-primary ring-1 ring-primary bg-primary/5' : 'border-border'
              }`}
            >
              <div className="flex items-center justify-between gap-1 flex-wrap">
                <Badge variant={isActive ? 'default' : isBaseline ? 'outline' : 'secondary'} className="text-[10px] font-mono gap-1">
                  {isActive && <Check className="w-2.5 h-2.5" />}
                  {isBaseline
                    ? zh
                      ? '0.00 基线'
                      : '0.00 Base'
                    : item.strength.toFixed(2)}
                </Badge>
                {typeof score === 'number' && (
                  <Badge variant="outline" className="text-[10px] font-mono">
                    QA {Math.round(score)}
                    {grade ? ` · ${grade}` : ''}
                  </Badge>
                )}
              </div>

              <div className="relative w-full aspect-square rounded overflow-hidden bg-background border border-border/60">
                <img
                  src={assetUrl(item.artifact.image_path)}
                  alt={`${loraName} ${item.strength.toFixed(2)}`}
                  className="w-full h-full object-contain"
                />
              </div>

              <span className="text-[11px] text-center text-muted-foreground group-hover:text-foreground transition-colors">
                {isActive
                  ? zh
                    ? '当前已选强度'
                    : 'Selected strength'
                  : isBaseline
                    ? zh
                      ? '设为 0.00（关闭效果）'
                      : 'Set 0.00 (off)'
                    : zh
                      ? `锁定强度 ${item.strength.toFixed(2)}`
                      : `Use ${item.strength.toFixed(2)}`}
              </span>
            </button>
          );
        })}
      </CardContent>
    </Card>
  );
};
