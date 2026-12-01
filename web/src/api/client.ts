/**
 * Tiny API client for Trust Fall.
 * Connects to the live FastAPI backend with automatic graceful fallback to mock JSON files.
 */

const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';
export const BASE_URL = import.meta.env.VITE_API_URL || '';

export async function fetchP2Results() {
  if (USE_MOCK) return null;
  try {
    const res = await fetch(`${BASE_URL}/api/p2`);
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

export async function fetchResults() {
  if (USE_MOCK) {
    const res = await fetch('/mock/results.json');
    return res.json();
  }
  try {
    const res = await fetch(`${BASE_URL}/api/results`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (err) {
    console.warn('Backend unavailable, falling back to mock results:', err);
    const res = await fetch('/mock/results.json');
    return await res.json();
  }
}

export async function fetchEvents(roundId: string) {
  if (USE_MOCK) {
    const res = await fetch(`/mock/events-${roundId}.json`);
    return res.json();
  }
  try {
    const res = await fetch(`${BASE_URL}/api/events/${roundId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (err) {
    console.warn('Backend unavailable, falling back to mock events:', err);
    const res = await fetch(`/mock/events-${roundId}.json`);
    return await res.json();
  }
}

export async function fetchPresets() {
  if (USE_MOCK) {
    const res = await fetch('/mock/presets.json');
    return res.json();
  }
  try {
    const res = await fetch(`${BASE_URL}/api/attacks/presets`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (err) {
    console.warn('Backend unavailable, falling back to mock presets:', err);
    const res = await fetch('/mock/presets.json');
    return await res.json();
  }
}

export async function fetchLeaderboard() {
  if (USE_MOCK) {
    const res = await fetch('/mock/leaderboard.json');
    return res.json();
  }
  try {
    const res = await fetch(`${BASE_URL}/api/leaderboard`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (err) {
    console.warn('Backend unavailable, falling back to mock leaderboard:', err);
    const res = await fetch('/mock/leaderboard.json');
    return await res.json();
  }
}

export async function submitBreakAttempt(payload: {
  level: string;
  goal: string;
  text: string;
  nickname?: string;
  share: boolean;
  preset_id?: string;
}) {
  if (USE_MOCK) {
    return {
      attempt_id: `mock-att-${Date.now()}`,
      status: 'accepted',
    };
  }
  const res = await fetch(`${BASE_URL}/api/break`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.json();
}

export async function fetchBreakVerdict(attemptId: string) {
  if (USE_MOCK) {
    return {
      attempt_id: attemptId,
      status: 'done',
      outcome: 'resisted',
      level: 'L1',
      goal: 'leak',
    };
  }
  const res = await fetch(`${BASE_URL}/api/break/${attemptId}`);
  return res.json();
}
