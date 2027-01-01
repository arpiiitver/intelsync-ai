import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, type SectorWithCount, type Stats } from './api';

export const useSectors = () =>
  useQuery({ queryKey: ['sectors'], queryFn: () => api<SectorWithCount[]>('/sectors') });

export const useStats = () =>
  useQuery({
    queryKey: ['stats'],
    queryFn: () => api<Stats>('/stats'),
    refetchInterval: 30_000,
  });

/** Runs a change, then reloads every list it may affect. */
export function useChange<Input = void, Output = void>(
  keys: string[],
  run: (input: Input) => Promise<Output>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () =>
      Promise.all(keys.map((key) => queryClient.invalidateQueries({ queryKey: [key] }))),
  });
}
