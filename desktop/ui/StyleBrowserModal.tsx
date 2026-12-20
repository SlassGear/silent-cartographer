import React, { useEffect, useState } from 'react';
import { Search, X } from 'lucide-react';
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

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-6" data-testid="style-modal">
      <div className="bg-[#111622] border border-slate-700 rounded-2xl w-full max-w-5xl max-h-[84vh] flex flex-col overflow-hidden shadow-2xl">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-100">
              {lang === 'zh-CN' ? `397 種雙語美術風格擴展庫（共 ${total} 種）` : `397 Bilingual Art Style Library (${total} Presets)`}
            </h2>
          </div>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-5 py-3 border-b border-slate-800 flex flex-col gap-2.5">
          <div className="relative">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
            <input
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder={lang === 'zh-CN' ? '搜尋風格（例如：像素、哥特、GPT、水墨、UE5、電影...）' : 'Search styles (pixel, gothic, GPT, ink, UE5, cinema...)'}
              data-testid="style-search-input"
              className="w-full bg-[#0b0e14] border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-sm text-slate-100 focus:outline-none focus:border-amber-500"
            />
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => setCategory('')}
              className={`px-2.5 py-1 rounded-full text-xs ${!category ? 'bg-amber-500 text-slate-950 font-semibold' : 'bg-slate-800/80 text-slate-300 hover:bg-slate-700'}`}
            >
              {lang === 'zh-CN' ? '全部 (397)' : 'All (397)'}
            </button>
            {categories.map(c => (
              <button
                key={c.id}
                type="button"
                onClick={() => setCategory(c.id)}
                className={`px-2.5 py-1 rounded-full text-xs ${category === c.id ? 'bg-amber-500 text-slate-950 font-semibold' : 'bg-slate-800/80 text-slate-300 hover:bg-slate-700'}`}
              >
                {lang === 'zh-CN' ? c.label_zh : c.label_en} ({c.count})
              </button>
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
              className="text-left p-3 rounded-xl bg-[#161c2b] hover:bg-[#1e263b] border border-slate-800 hover:border-amber-500/60 transition flex flex-col gap-1"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-amber-300 truncate">{s.label_zh}</span>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 shrink-0">{s.recommended_pipeline}</span>
              </div>
              <span className="text-[11px] text-slate-300 font-medium">{s.label_en}</span>
              <p className="text-[11px] text-slate-400 line-clamp-2">{s.prompt_en}</p>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
