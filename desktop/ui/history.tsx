import React from 'react';
import { Columns2, Lock, RotateCcw, Star, Trash2 } from 'lucide-react';
import type { Translate } from '@/components/advanced-settings';
import type { Lang } from './i18n';
import { assetUrl, type ArtifactRecord } from './types';

export const ARTIFACT_DRAG = 'application/x-cartographer-artifact';

export const artifactName = (t: Translate, art: ArtifactRecord) => {
  const imported = String(art.recipe?.original_path ?? '').split(/[\\/]/).pop();
  return (art.mode === 'import' && imported) || t(`mode.${art.mode}`);
};

function qaGradeOf(art: ArtifactRecord): string | null {
  if (art.mode === 'import' || !art.qa) return null;
  if (art.qa.grade) return String(art.qa.grade).toUpperCase();
  if (typeof art.qa.total_score !== 'number') return null;
  if (art.qa.passed === false) return 'C';
  if (art.qa.total_score >= 95) return 'S';
  if (art.qa.total_score >= 90) return 'A';
  if (art.qa.total_score >= 85) return 'B';
  return 'C';
}

function gradeBadgeClass(grade: string): string {
  switch (grade) {
    case 'S':
      return 'bg-emerald-600/90 text-white';
    case 'A':
      return 'bg-blue-600/90 text-white';
    case 'B':
      return 'bg-amber-600/90 text-white';
    default:
      return 'bg-destructive/90 text-white';
  }
}

interface HistoryProps {
  t: Translate;
  lang?: Lang;
  artifacts: ArtifactRecord[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onDragChange: (dragging: boolean) => void;
  compareId?: string | null;
  styleLockArtifactId?: string | null;
  onToggleStar?: (id: string, starred: boolean) => void;
  onLoadRecipe?: (artifact: ArtifactRecord) => void;
  onToggleCompare?: (id: string) => void;
  onPinStyleLock?: (artifact: ArtifactRecord) => void;
  onDeleteArtifact?: (id: string) => void;
}

export function History({
  t,
  lang,
  artifacts,
  selectedId,
  onSelect,
  onDragChange,
  compareId,
  styleLockArtifactId,
  onToggleStar,
  onLoadRecipe,
  onToggleCompare,
  onPinStyleLock,
  onDeleteArtifact,
}: HistoryProps) {
  const isZh = lang ? lang === 'zh-CN' : t('history.title') === '作品';
  const hasActions = Boolean(
    onToggleStar || onLoadRecipe || onToggleCompare || onPinStyleLock || onDeleteArtifact,
  );

  return (
    <aside className="history" aria-label={t('history.title')} data-testid="history">
      <h2 className="text-xs font-semibold m-0">{t('history.title')}</h2>
      <p className="setting-hint">{t(artifacts.length > 0 ? 'history.hint' : 'history.empty')}</p>
      {artifacts.map(art => {
        const grade = qaGradeOf(art);
        const isStarred = Boolean(art.starred);
        const isCompare = compareId === art.id;
        const isStyleLocked = styleLockArtifactId === art.id;

        return (
          <div
            key={art.id}
            role="button"
            tabIndex={0}
            draggable
            onDragStart={e => {
              e.dataTransfer.setData(ARTIFACT_DRAG, art.id);
              e.dataTransfer.effectAllowed = 'copy';
              onDragChange(true);
            }}
            onDragEnd={() => onDragChange(false)}
            onClick={() => onSelect(art.id)}
            onKeyDown={e => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onSelect(art.id);
              }
            }}
            aria-pressed={art.id === selectedId}
            data-testid={`artifact-card-${art.id}`}
            className="history-card group relative cursor-pointer"
          >
            <div className="relative overflow-hidden rounded-[5px]">
              <img
                src={assetUrl(art.extras?.pixel?.preview_path || art.extras?.ui?.true_size_path || art.image_path)}
                alt=""
                draggable={false}
                className={art.mode === 'pixel' ? 'checker-bg pixelated' : 'checker-bg'}
              />

              {/* Top-left subtle status indicators (star / compare / style lock) */}
              {(isStarred || isCompare || isStyleLocked) && (
                <div className="absolute top-1 left-1 flex items-center gap-1 pointer-events-none">
                  {isStarred && (
                    <span className="inline-flex items-center justify-center size-4 rounded bg-black/65 text-amber-400">
                      <Star className="size-2.5 fill-current" />
                    </span>
                  )}
                  {isCompare && (
                    <span className="inline-flex items-center px-1 h-4 rounded bg-blue-600/90 text-white text-[9px] font-semibold">
                      {isZh ? '对比' : 'A/B'}
                    </span>
                  )}
                  {isStyleLocked && (
                    <span className="inline-flex items-center justify-center size-4 rounded bg-primary/90 text-primary-foreground">
                      <Lock className="size-2.5" />
                    </span>
                  )}
                </div>
              )}

              {/* Top-right subtle QA grade pill */}
              {grade && (
                <span
                  className={`absolute top-1 right-1 inline-flex items-center justify-center min-w-4 h-4 px-1 rounded text-[10px] font-bold leading-none pointer-events-none ${gradeBadgeClass(grade)}`}
                  title={`QA ${art.qa.total_score ?? ''}`}
                >
                  {grade}
                </span>
              )}

              {/* Compact zero-layout-shift hover/focus action bar */}
              {hasActions && (
                <div
                  className="absolute inset-x-1 bottom-1 flex items-center justify-center gap-0.5 rounded bg-black/70 backdrop-blur-[2px] p-0.5 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity"
                  onClick={e => e.stopPropagation()}
                >
                  {onToggleStar && (
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        onToggleStar(art.id, !isStarred);
                      }}
                      title={isStarred ? (isZh ? '取消星标' : 'Unstar') : isZh ? '星标收藏' : 'Star'}
                      aria-label={isStarred ? (isZh ? '取消星标' : 'Unstar') : isZh ? '星标收藏' : 'Star'}
                      data-testid={`star-artifact-${art.id}`}
                      className={`inline-flex items-center justify-center size-5 rounded border-0 bg-transparent hover:bg-white/15 ${
                        isStarred ? 'text-amber-400' : 'text-white/90'
                      }`}
                    >
                      <Star className={`size-3 ${isStarred ? 'fill-current' : ''}`} />
                    </button>
                  )}
                  {onLoadRecipe && (
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        onLoadRecipe(art);
                      }}
                      title={isZh ? '载入配方参数' : 'Load recipe'}
                      aria-label={isZh ? '载入配方参数' : 'Load recipe'}
                      data-testid={`load-recipe-${art.id}`}
                      className="inline-flex items-center justify-center size-5 rounded border-0 bg-transparent text-white/90 hover:bg-white/15"
                    >
                      <RotateCcw className="size-3" />
                    </button>
                  )}
                  {onToggleCompare && (
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        onToggleCompare(art.id);
                      }}
                      title={isCompare ? (isZh ? '取消对比固定' : 'Unpin A/B compare') : isZh ? '固定为对比图' : 'Pin for A/B compare'}
                      aria-label={isCompare ? (isZh ? '取消对比固定' : 'Unpin A/B compare') : isZh ? '固定为对比图' : 'Pin for A/B compare'}
                      data-testid={`compare-artifact-${art.id}`}
                      className={`inline-flex items-center justify-center size-5 rounded border-0 bg-transparent hover:bg-white/15 ${
                        isCompare ? 'text-blue-300' : 'text-white/90'
                      }`}
                    >
                      <Columns2 className="size-3" />
                    </button>
                  )}
                  {onPinStyleLock && (
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        onPinStyleLock(art);
                      }}
                      title={isStyleLocked ? (isZh ? '已锁定为项目风格' : 'Pinned as project style') : isZh ? '锁定为项目风格' : 'Pin project style'}
                      aria-label={isStyleLocked ? (isZh ? '已锁定为项目风格' : 'Pinned as project style') : isZh ? '锁定为项目风格' : 'Pin project style'}
                      data-testid={`pin-style-${art.id}`}
                      className={`inline-flex items-center justify-center size-5 rounded border-0 bg-transparent hover:bg-white/15 ${
                        isStyleLocked ? 'text-sky-300' : 'text-white/90'
                      }`}
                    >
                      <Lock className="size-3" />
                    </button>
                  )}
                  {onDeleteArtifact && (
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        onDeleteArtifact(art.id);
                      }}
                      title={isZh ? '删除作品' : 'Delete artifact'}
                      aria-label={isZh ? '删除作品' : 'Delete artifact'}
                      data-testid={`delete-artifact-${art.id}`}
                      className="inline-flex items-center justify-center size-5 rounded border-0 bg-transparent text-red-300 hover:bg-red-500/30"
                    >
                      <Trash2 className="size-3" />
                    </button>
                  )}
                </div>
              )}
            </div>

            <span className="flex items-baseline gap-2 min-w-0 text-xs">
              <span className="font-medium truncate">{artifactName(t, art)}</span>
              <span className="ml-auto shrink-0 text-muted-foreground tabular-nums">
                {art.width}×{art.height}
              </span>
            </span>
          </div>
        );
      })}
    </aside>
  );
}
