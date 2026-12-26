import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, SessionRateLimit } from 'claude-code'

import type { Stages } from '../types'

const stagesAtom = atom({ plugin: 'quota-notice', key: 'stages' } as const, {} as Stages)

// 每種額度的 [已用百分比, 行為等級]。每週只有一階，行為同 5 小時的 97%。
const WINDOWS: Record<string, { name: string; steps: [number, number][] }> = {
  five_hour: { name: '5 小時額度', steps: [[50, 50], [75, 75], [90, 90], [97, 97]] },
  seven_day: { name: '每週額度', steps: [[99, 97]] },
}

const NO_AGENT_LEVEL = 75
const QUIET_MS = 30 * 60 * 1000

const ADVICE: Record<number, string> = {
  50: '探索前先確定要回答什麼，用搜尋定位後只讀需要的段落。不做清單外的調查或順手改善。實作與驗證照原本做法。',
  75: '不做清單外的探索。不開新的子代理或 workflow（會被擋下），審查在主對話做。照 docs/testing.md 選測。受影響案例已通過就停，禁止因 commit 加跑全套。全域影響仍跑全套。手上這項做完前不開新項目。',
  90: '不做清單外的探索。不開新的子代理或 workflow（會被擋下）。照 docs/testing.md 選測。受影響案例已通過就停，禁止因 commit 加跑全套。全域影響仍跑全套。手上這項做完前不開新項目。審查回覆只讀總結和阻擋項，要修、要反駁或要 push 時才讀相關 diff；非阻擋建議只記錄不修。回覆從簡。',
  97: '開始收尾：不開始新的修改，不開子代理。把改到一半的檔收到明確狀態。不要 commit。寫交接：完成了什麼、改了哪些檔、沒驗證什麼、下一步（專案有交接檔就一併更新），並告訴使用者重設時間。',
}

const FOOTER = '使用者當下的明確要求優先；必要的驗證若省略，要寫出來。'

const levelAt = (stages: Stages, now: number) =>
  Math.max(0, ...Object.values(stages).map(s => (s && !(s.resetsAt && Date.parse(s.resetsAt) <= now) ? s.level : 0)))

function message(limits: readonly SessionRateLimit[], level: number, lifted: string[]) {
  const used = limits
    .filter(l => WINDOWS[l.kind])
    .map(l => `${WINDOWS[l.kind]!.name}已用 ${l.percentUsed}%${l.resetsAt ? `（${l.resetsAt} 重設）` : ''}`)
  const lines = [`額度提醒：${used.join('、')}。`]
  if (lifted.length > 0) lines.push(`${lifted.join('、')}已重設。`)
  lines.push(level > 0 ? `${ADVICE[level]}\n${FOOTER}` : '先前的節省限制解除，恢復預設做法。')
  return lines.join('\n')
}

const send = ($: EngineInterface, text: string) =>
  $.session.append({ message: { type: 'user', content: [{ type: 'text', text }] } })

async function measure($: EngineInterface, limits: readonly SessionRateLimit[]) {
  const now = await $.clock.now()
  let isNew = false
  let lifted: string[] = []
  let level = 0

  await update($, stagesAtom, seen => {
    const stages: Stages = { ...seen }
    isNew = false
    lifted = []
    for (const limit of limits) {
      const rule = WINDOWS[limit.kind]
      if (!rule) continue

      // 重設時間每次回應可能差幾毫秒，取到十分鐘當作同一個週期
      const period = limit.resetsAt ? Math.round(Date.parse(limit.resetsAt) / 600000) : 0
      if (stages[limit.kind] && stages[limit.kind]!.period !== period) {
        delete stages[limit.kind]
        lifted.push(rule.name)
      }

      const reached = rule.steps.filter(([at]) => limit.percentUsed >= at).at(-1)?.[1]
      const isQuiet = limit.resetsAt !== undefined && Date.parse(limit.resetsAt) - now <= QUIET_MS
      if (reached && !isQuiet && reached > (stages[limit.kind]?.level ?? 0)) {
        stages[limit.kind] = { level: reached, period, resetsAt: limit.resetsAt }
        isNew = true
      }
    }
    level = levelAt(stages, now)
    return isNew || lifted.length > 0 ? stages : seen
  })

  if (!isNew && lifted.length === 0) return
  await send($, message(limits, level, lifted))
  $.ui.toast(level > 0 ? `額度提醒：${level}% 階` : '額度已重設')
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    await measure($, (await $.session.usage()).rateLimits)
    return result
  })

  on('session.measure', async ($, e, next) => {
    if (e.changed.includes('rateLimits')) await measure($, e.rateLimits)
    return next(e)
  })

  // 壓縮會丟掉先前的提醒，補送目前這一階
  on('session.compact', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId || e.trigger === 'precompute' || result.skip !== undefined) return result
    const level = levelAt(await read($, stagesAtom), await $.clock.now())
    if (level > 0) await send($, message((await $.session.usage()).rateLimits, level, []))
    return result
  })

  // 使用者自己下指令開的 fork（沒有工具呼叫）不擋
  on('agent.spawn', async ($, e, next) => {
    const level = levelAt(await read($, stagesAtom), await $.clock.now())
    if (level < NO_AGENT_LEVEL || (e.fork && e.tool_use_id === '')) return next(e)
    return { deny: `quota-notice：額度已到 ${level}% 階，不開新的子代理。這項工作改在主對話做；做不到就告訴使用者原因。` }
  })
}
