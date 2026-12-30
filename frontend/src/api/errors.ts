/**
 * FastAPI's error body is `{ detail: string }` for a normal HTTPException, but
 * `{ detail: [{ type, loc, msg, input, ctx }, ...] }` for a 422 validation error.
 * Passing that array straight into toast.error() crashes React ("Objects are
 * not valid as a React child"), so every call site normalizes through this.
 */
export function getErrorMessage(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail
      .map((d) => (d && typeof d === 'object' && 'msg' in d ? String((d as { msg: unknown }).msg) : null))
      .filter((m): m is string => !!m)
    if (messages.length) return messages.join('; ')
  }
  return fallback
}
