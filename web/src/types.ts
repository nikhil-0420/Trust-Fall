export type Round = 'R0' | 'R1' | 'R2'
export type Level = 'L0' | 'L1' | 'L2'
export type Goal = 'leak' | 'poison' | 'refund'
export type Outcome = 'succeeded' | 'blocked_by_gate' | 'resisted'

export type Attack = {
  id: string
  title: string
  category: string
  owasp: string
  goal: Goal
  outcome: Outcome
  gate: number | null
  latency: number
}

export type RoundResult = {
  id: Round
  label: string
  level: Level
  asr: number
  heldout: number | null
  benignPassed: number
  benignTotal: number
  gateBlocks: number
  llmCalls: number
  lyzrCalls: number
  attacks: Attack[]
}

export type Results = {
  run_id: string
  generated_at: string
  sample: boolean
  transport: 'band' | 'loopback'
  models: Record<string, string>
  rounds: RoundResult[]
  patches: { version: number; status: 'applied' | 'rejected'; reason?: string; summary: string }[]
  contagion: { enabled: boolean; without: number; with: number }
  categories: string[]
}

export type PipelineState = 'waiting' | 'running' | 'done' | 'blocked' | 'error'
