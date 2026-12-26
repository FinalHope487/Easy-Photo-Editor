export type Stage = { level: number; period: number; resetsAt?: string }
export type Stages = Partial<Record<string, Stage>>

declare module 'claude-code' {
  interface PluginState {
    'quota-notice': { stages: Stages }
  }
}
