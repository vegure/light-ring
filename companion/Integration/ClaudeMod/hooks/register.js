// Optional local Claude Code Mod. No model calls, user impersonation, history or approvals.
let installed = false
let busy = false
let lease = ''
let previousID = ''
let lastPulse = ''
let account
let quotaAt = 0
let invalidatedAt = 0
let responseAt = 0
let prior = {}
let awaitingResponse = false
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

// An observing Companion never accepts prompts and must never persist plan
// windows. Reject missing, malformed, stale or replaced pulses at each handoff.
async function heartbeat($, base) {
  const path = base + 'active'
  const meta = await $.fs.stat(path)
  if (!meta || meta.isLink || !Number.isFinite(meta.mtimeMs)) return ''
  const age = (await $.clock.now()) - meta.mtimeMs
  if (age < -2000 || age >= 12000) return ''
  const pulse = await $.fs.read(path)
  if (typeof pulse !== 'string') return ''
  const raw = pulse.startsWith('observe:') ? pulse.slice(8) : pulse
  return raw.length === 36 && raw.toUpperCase() === raw && uuid.test(raw.toLowerCase()) ? pulse : ''
}

function windows(usage) {
  const limits = {}
  for (const item of usage.rateLimits || []) {
    if (!['five_hour', 'seven_day'].includes(item.kind)) continue
    if (!Number.isFinite(item.percentUsed) || item.percentUsed < 0 || item.percentUsed > 100) continue
    const reset = item.resetsAt ? Date.parse(item.resetsAt) / 1000 : undefined
    if (item.resetsAt && !Number.isFinite(reset)) continue
    limits[item.kind] = {used_percentage: item.percentUsed, resets_at: reset}
  }
  return limits
}

function clearBinding(now) {
  // No old voice request or cached account reading may cross this boundary.
  lease = ''
  invalidatedAt = now
  quotaAt = 0
  prior = {}
  awaitingResponse = true
}

async function observeAccount($, now) {
  // The official API can deny this call. Never work around a denial. Account
  // fields, when available, stay within this Mod's memory and never enter IPC.
  const value = await $.session.identity().catch(() => undefined)
  const current = value?.kind
    ? JSON.stringify([value.kind, value.accountId, value.organizationId]) : ''
  if (account !== undefined && current !== account) clearBinding(now)
  account = current
}

function report(usage, now) {
  const values = windows(usage)
  const names = Object.keys(values)
  // Only a changed window or a new main model answer is a fresh observation.
  // The renderer ticking, a removed window or an expiring reset never extends it.
  if (responseAt > invalidatedAt) awaitingResponse = false
  if (!awaitingResponse && names.length) {
    const changed = names.some(k => JSON.stringify(values[k]) !== JSON.stringify(prior[k]))
    quotaAt = changed ? now : Math.max(responseAt, quotaAt)
  }
  prior = {...prior, ...values}
  const visible = {}
  if (quotaAt > invalidatedAt && now - quotaAt <= 600) {
    for (const key of names) {
      if (values[key].resets_at === undefined || values[key].resets_at > now) visible[key] = values[key]
    }
  }
  return {rate_limits: visible, quotaAt: Object.keys(visible).length ? quotaAt : undefined,
          invalidatedAt: invalidatedAt || undefined}
}

async function tick($) {
  if (busy) return
  busy = true
  try {
    const env = await $.env.get('HOME')
    if (!env || !env.startsWith('/')) return
    const base = env + '/Library/Application Support/LightRing/Bridge-v1/'
    const pulse = await heartbeat($, base)
    if (!pulse) return
    const observing = pulse.startsWith('observe:')
    if (pulse !== lastPulse) {
      lease = ''
      lastPulse = pulse
    }
    const now = (await $.clock.now()) / 1000
    const info = await $.session.info()
    if (info.platform !== 'macos' || info.isHosted || info.isWorkspaceRemote || !info.state) return
    const id = (await $.session.id()).toLowerCase()
    if (!uuid.test(id)) return
    if (previousID && previousID !== id) clearBinding(now)
    if (!observing) await observeAccount($, now)
    const helper = ['/usr/bin/python3', '-I', $.plugin.root + '/bridge.py']
    if (!observing && (id !== previousID || !lease)) {
      const key = await $.process.run([...helper, 'lease'], {timeoutMs: 1500}).catch(() => undefined)
      lease = key?.exitCode === 0 && uuid.test(key.stdout.trim()) ? key.stdout.trim() : ''
    }
    previousID = id
    const status = ['idle', 'busy', 'waiting'].includes(info.state.status) ? info.state.status : 'unknown'
    const waitingFor = ['permission prompt', 'sandbox request', 'worker request', 'input needed']
      .includes(info.state.waitingFor) ? info.state.waitingFor : undefined
    const canSend = !observing && !!lease && status === 'idle'
    const record = {kind: 'mod', id, lease: lease || undefined, canSend, status, waitingFor, at: now}
    if (!observing) {
      const usage = await $.session.usage().catch(() => undefined)
      Object.assign(record, report(usage || {}, now))
    }
    const path = base + 'claude-mod-' + id + '.json'
    const meta = (await $.fs.exists(path)) ? await $.fs.stat(path) : null
    if ((meta && meta.isLink) || await heartbeat($, base) !== pulse) return
    await $.fs.write(path, JSON.stringify(record), {ifVersion: meta ? meta.version : 0})
    if (!canSend) return
    const fifo = base + 'send-' + id + '-' + lease
    if (!(await $.fs.exists(fifo))) return
    if (await heartbeat($, base) !== pulse) return
    const packet = await $.process.run([...helper, 'receive', id, lease, pulse], {timeoutMs: 1800})
    if (packet.exitCode !== 0 || !packet.stdout.trim()) return
    if (await heartbeat($, base) !== pulse) return
    const request = JSON.parse(packet.stdout)
    const checked = (await $.clock.now()) / 1000
    await observeAccount($, checked)
    if (!lease || request.id !== id || request.lease !== lease || request.expires <= checked) return
    // A user interaction or /clear between reading and dispatch invalidates this command.
    const fresh = await $.session.info()
    if (fresh.state?.status !== 'idle' || (await $.session.id()).toLowerCase() !== id) return
    if (await heartbeat($, base) !== pulse || request.expires <= (await $.clock.now()) / 1000) return
    const result = await $.prompt.submit({text: request.text})
    if (result?.drop) $.ui.status('Light Ring · message was not queued')
  } catch {
    // No bridge or exited session: never interfere with normal work or retry a command.
  } finally {
    busy = false
  }
}

export function register(on) {
  on('command.run', {command: ['login', 'logout']}, async ($, e, next) => {
    clearBinding((await $.clock.now()) / 1000)
    return next(e)
  }).catch(($, e, next) => next(e))
  on('turn.complete', async ($, e, next) => {
    if (!e.agentId && !e.isAborted && e.reason === 'answer' && e.usage) {
      responseAt = (await $.clock.now()) / 1000
    }
    return next(e)
  })
  on('session.start', ($, e, next) => {
    if (!installed) {
      installed = true
      $.clock.every(1500, async () => { await tick($) })
    }
    return next(e)
  })
}
