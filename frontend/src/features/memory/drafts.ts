export function memoryDraftKey(userId: string, instrumentId: string) {
  return `investment-memory-draft:${userId}:${instrumentId}`;
}

export function hasMemoryDraft(userId: string, instrumentId: string) {
  try {
    const value = JSON.parse(localStorage.getItem(memoryDraftKey(userId, instrumentId)) ?? "null") as { body?: string } | null;
    return Boolean(value?.body?.trim());
  } catch { return false; }
}
