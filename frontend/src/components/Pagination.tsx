import { ChevronLeft, ChevronRight } from 'lucide-react';

interface Props {
  page: number;
  pages: number;
  onChange: (page: number) => void;
}

export default function Pagination({ page, pages, onChange }: Props) {
  if (pages <= 1) return null;
  const button = 'btn btn-quiet btn-small px-2';
  return (
    <nav aria-label="Pages" className="no-print flex items-center justify-center gap-3 text-sm tabular-nums">
      <button
        type="button"
        aria-label="Previous page"
        className={button}
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
      >
        <ChevronLeft size={18} />
      </button>
      Page {page} of {pages}
      <button
        type="button"
        aria-label="Next page"
        className={button}
        disabled={page >= pages}
        onClick={() => onChange(page + 1)}
      >
        <ChevronRight size={18} />
      </button>
    </nav>
  );
}
