import { api } from "../api";
import { useApi } from "../ui";

const TICKET_LIMIT = 100; // /api/decisions returns at most this many

/** How many answers wait for a person: exact from /api/activity when available, else the decisions list (capped). */
export function useWaiting(refreshKey: number) {
  const activity = useApi(api.activity, refreshKey);
  const decisions = useApi(() => api.decisions("PENDING"), refreshKey);
  const exact = activity.data?.health.waiting_signoffs;
  const listed = decisions.data?.total ?? decisions.data?.tickets.length;
  const n = exact ?? listed;
  const capped = exact === undefined && decisions.data?.total === undefined && listed === TICKET_LIMIT;
  return {
    n,
    label: n === undefined ? undefined : `${n}${capped ? "+" : ""}`,
    oldestHours: activity.data?.health.oldest_wait_hours ?? null,
    error: n === undefined ? decisions.error : undefined,
  };
}
