// Optional local Claude Code Mod. No model calls, user impersonation, history or approvals.
let installed = false
let busy = false
let lease = ''
let previousID = ''
let account
let quotaAt = 0
let invalidatedAt = 0
let responseAt = 0
let prior = {}
let awaitingResponse = false
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/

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
    const pulse = await $.fs.stat(base + 'active')
    const now = (await $.clock.now()) / 1000
    if (!pulse || pulse.isLink || now - pulse.mtimeMs / 1000 > 12) return
    const info = await $.session.info()
    if (info.platform !== 'macos' || info.isHosted || info.isWorkspaceRemote || !info.state) return
    const id = (await $.session.id()).toLowerCase()
    if (!uuid.test(id)) return
    if (previousID && previousID !== id) clearBinding(now)
    await observeAccount($, now)
    const helper = ['/usr/bin/python3', '-I', $.plugin.root + '/bridge.py']
    if (id !== previousID || !lease) {
      const key = await $.process.run([...helper, 'lease'], {timeoutMs: 1500})
      if (key.exitCode !== 0 || !uuid.test(key.stdout.trim())) return
      lease = key.stdout.trim()
      previousID = id
    }
    const record = {kind: 'mod', id, lease, status: info.state.status, waitingFor: info.state.waitingFor,
                    at: now, ...report(await $.session.usage(), now)}
    const path = base + 'claude-mod-' + id + '.json'
    const meta = (await $.fs.exists(path)) ? await $.fs.stat(path) : null
    if (meta && meta.isLink) return
    await $.fs.write(path, JSON.stringify(record), {ifVersion: meta ? meta.version : 0})
    if (info.state.status !== 'idle') return
    const fifo = base + 'send-' + id + '-' + lease
    if (!(await $.fs.exists(fifo))) return
    const packet = await $.process.run([...helper, 'receive', id, lease], {timeoutMs: 1800})
    if (packet.exitCode !== 0 || !packet.stdout.trim()) return
    const request = JSON.parse(packet.stdout)
    const checked = (await $.clock.now()) / 1000
    await observeAccount($, checked)
    if (!lease || request.id !== id || request.lease !== lease || request.expires <= checked) return
    // A user interaction or /clear between reading and dispatch invalidates this command.
    const fresh = await $.session.info()
    if (fresh.state?.status !== 'idle' || (await $.session.id()).toLowerCase() !== id) return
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
