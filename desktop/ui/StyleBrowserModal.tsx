import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import type { Lang } from './i18n';
import type { StyleItem } from './types';

interface StyleBrowserModalProps {
  open: boolean;
  lang: Lang;
  categories: Array<{ id: string; label_zh: string; label_en: string; count: number }>;
  onClose: () => void;
  onSelect: (style: StyleItem) => void;
}

export const StyleBrowserModal: React.FC<StyleBrowserModalProps> = ({
  open,
  lang,
  categories,
  onClose,
  onSelect,
}) => {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<string>('');
  const [styles, setStyles] = useState<StyleItem[]>([]);
  const [total, setTotal] = useState(397);

  useEffect(() => {
    if (!open) return;
    let active = true;
    window.studio
      .call<{ styles: StyleItem[]; total: number }>('styles.search', { query, category: category || null, limit: 120 })
      .then(res => {
        if (!active) return;
        setStyles(res.styles);
        setTotal(res.total);
      })
      .catch(console.error);
    return () => {
      active = false;
    };
  }, [open, query, category]);

  return (
    <Dialog open={open} onOpenChange={v => !v && onClose()}>
      <DialogContent className="sm:max-w-5xl max-h-[84vh] flex flex-col p-0 overflow-hidden" data-testid="style-modal">
        <DialogHeader className="px-5 py-4 border-b border-border">
          <DialogTitle>
            {lang === 'zh-CN' ? `397 種雙語美術風格擴展庫（共 ${total} 種）` : `397 Bilingual Art Style Library (${total} Presets)`}
          </DialogTitle>
        </DialogHeader>

        <div className="px-5 py-3 border-b border-border flex flex-col gap-2.5 bg-muted/40">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-2.5 top-2 text-muted-foreground" />
            <Input
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder={lang === 'zh-CN' ? '搜尋風格（例如：像素、哥特、GPT、水墨、UE5、電影...）' : 'Search styles (pixel, gothic, GPT, ink, UE5, cinema...)'}
              data-testid="style-search-input"
              className="pl-8 bg-background"
            />
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Button type="button" size="xs" variant={!category ? 'default' : 'outline'} onClick={() => setCategory('')}>
              {lang === 'zh-CN' ? '全部 (397)' : 'All (397)'}
            </Button>
            {categories.map(c => (
              <Button
                key={c.id}
                type="button"
                size="xs"
                variant={category === c.id ? 'default' : 'outline'}
                onClick={() => setCategory(c.id)}
              >
                {lang === 'zh-CN' ? c.label_zh : c.label_en} ({c.count})
              </Button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {styles.map(s => (
            <button
              key={s.id}
              type="button"
              onClick={() => {
                onSelect(s);
                onClose();
              }}
              data-testid={`style-item-${s.id}`}
              className="text-left p-3 rounded-lg bg-card hover:bg-muted border border-border transition flex flex-col gap-1"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-foreground truncate">{s.label_zh}</span>
                <Badge variant="secondary" className="text-[10px] shrink-0">
                  {s.recommended_pipeline}
                </Badge>
              </div>
              <span className="text-[11px] text-muted-foreground font-medium">{s.label_en}</span>
              <p className="text-[11px] text-muted-foreground line-clamp-2">{s.prompt_en}</p>
            </button>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
};
