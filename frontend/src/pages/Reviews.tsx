import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { ArrowRight } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import Pagination from '../components/Pagination';
import { ProofBody } from '../components/Proof';
import { Empty, ErrorNote, LoadingSpinner, PageTitle } from '../components/ui';
import { useAuth } from '../context/auth';
import { api, type Page, type Review } from '../lib/api';
import { fieldName } from '../lib/format';
import { useChange, useSectors } from '../lib/queries';

const ACTIONS: Record<Review['kind'], { yes: string; no: string }> = {
  sector: { yes: 'Use this sector', no: 'Keep as it is' },
  value: { yes: 'Use the new value', no: 'Keep as it is' },
  person: { yes: 'Add this contact', no: 'Not right' },
  departure: { yes: 'They have left', no: 'Still there' },
};

function Question({ review }: { review: Review }) {
  const sectors = useSectors();
  const proposed =
    review.kind === 'sector'
      ? (sectors.data?.find((s) => s.slug === review.proposed)?.name ?? review.proposed)
      : review.proposed;
  if (review.kind === 'person' || review.kind === 'departure') {
    return (
      <p>
        <span className="text-lg font-semibold">{review.person_name}</span>
        <span className="block text-muted">{proposed}</span>
      </p>
    );
  }
  return (
    <div>
      <p className="text-[0.8125rem] font-semibold text-muted">{fieldName(review.kind === 'sector' ? 'primary_sector' : review.field)}</p>
      <p className="flex flex-wrap items-center gap-x-2.5">
        <span className={`text-muted ${review.current ? 'line-through decoration-1' : ''}`}>{review.current ?? 'Not set'}</span>
        <ArrowRight size={15} className="text-muted" aria-label="would become" />
        <span className="text-lg font-semibold">{proposed}</span>
      </p>
    </div>
  );
}

export default function Reviews() {
  const { user } = useAuth();
  const [page, setPage] = useState(1);
  const reviews = useQuery({
    queryKey: ['reviews', page],
    queryFn: () => api<Page<Review>>(`/reviews?page=${page}&page_size=10`),
    placeholderData: keepPreviousData,
  });
  const decide = useChange(['reviews', 'stats', 'companies', 'company', 'alerts'], ({ id, yes }: { id: string; yes: boolean }) =>
    api(`/reviews/${id}/${yes ? 'approve' : 'reject'}`, 'POST'),
  );
  const pages = Math.max(1, Math.ceil((reviews.data?.total ?? 0) / 10));
  if (reviews.data && page > pages) setPage(pages);

  return (
    <div className="space-y-6 max-w-4xl">
      <PageTitle title="Review">
        Findings that research was unsure about, or that disagree with what a person entered.
        Nothing here is used until someone decides.
      </PageTitle>
      <ErrorNote error={reviews.error ?? decide.error} />
      {reviews.isPending && <LoadingSpinner />}
      {reviews.data?.total === 0 && (
        <Empty title="All decided">New questions will appear here as companies are researched.</Empty>
      )}
      <ul className="space-y-4">
        {reviews.data?.items.map((review) => (
          <li key={review.id} className="card p-5 sm:p-6">
            <Link to={`/dashboard/companies/${review.company_id}`} className="link text-sm font-semibold">{review.company_name}</Link>
            <div className="mt-3 grid md:grid-cols-[1fr_1.1fr] gap-x-10 gap-y-5">
              <div>
                <Question review={review} />
                <p className="text-sm text-muted mt-3">{review.reason}</p>
              </div>
              <div className="md:border-l border-line md:pl-8"><ProofBody proof={review.proof} /></div>
            </div>
            {user?.role !== 'viewer' && (
              <div className="flex flex-wrap gap-2 mt-5">
                <button type="button" className="btn btn-primary" disabled={decide.isPending} onClick={() => decide.mutate({ id: review.id, yes: true })}>
                  {ACTIONS[review.kind].yes}
                </button>
                <button type="button" className="btn btn-quiet" disabled={decide.isPending} onClick={() => decide.mutate({ id: review.id, yes: false })}>
                  {ACTIONS[review.kind].no}
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <Pagination page={page} pages={pages} onChange={setPage} />
    </div>
  );
}
