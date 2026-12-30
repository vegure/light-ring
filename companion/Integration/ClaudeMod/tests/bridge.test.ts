import { expect, mock, test } from 'claude-code/testing'

const id = '11111111-2222-3333-4444-555555555555'
const lease = '66666666-7777-8888-9999-aaaaaaaaaaaa'
const generation = 'DDDDDDDD-CCCC-BBBB-AAAA-111111111111'

async function roundTrip($, on, mode) {
  const clock = mock.clock(on, {now: Date.now()})
  mock.env(on, {HOME: '/example'})
  const out = []
  const incoming = []
  let received = false
  let identityCalls = 0
  let usageCalls = 0
  let fifoCalls = 0
  let processCalls = 0
  on('session.start', () => ({cwd: '/example/work'}))
  on('session.id', () => ({value: mode === 'switched' && received ? lease : id}))
  on('session.identity', () => {
    identityCalls++
    return {value: {deny: 'unavailable in this client'}}
  })
  on('session.info', () => ({value: {
    platform: 'macos', isHosted: mode === 'remote',
    state: mode === 'approval' || (mode === 'busy' && received)
      ? {status: 'waiting', waitingFor: 'permission prompt'} : {status: 'idle'}
  }}))
  on('session.usage', () => {
    usageCalls++
    return {value: {rateLimits: [
    {kind: 'five_hour', percentUsed: 30, resetsAt: '2099-01-01T00:00:00Z'},
    {kind: 'seven_day', percentUsed: 40},
    {kind: 'spend_limit', percentUsed: 90}
    ]}}
  })
  on('fs.stat', () => ({value: {mtimeMs: Date.now() - (mode === 'offline' ? 30000 : 0), isLink: false}}))
  on('fs.read', () => ({value: mode === 'invalid' ? 'test' : mode === 'observe' ||
    (mode === 'disarmed' && received) ? 'observe:' + generation : generation}))
  on('fs.exists', ($, e) => {
    if (e.path.includes('/send-')) fifoCalls++
    return {value: e.path.includes('/send-')}
  })
  on('fs.write', ($, e) => {
    out.push(JSON.parse(e.text))
    return {value: {version: 1, isSet: true}}
  })
  on('process.run', ($, e) => {
    processCalls++
    if (e.argv.includes('lease')) return {value: {exitCode: 0, stdout: lease, stderr: ''}}
    received = true
    const request = {id, lease: mode === 'stale' ? id : lease, text: 'Run tests.',
                     expires: Date.now() / 1000 + (mode === 'expired' ? -1 : 3)}
    return {value: {exitCode: 0, stdout: JSON.stringify(request), stderr: ''}}
  })
  on('prompt.submit', ($, e) => {
    incoming.push(e.text)
    return {text: e.text}
  })
  await $.session.start({surface: 'terminal', isInteractive: true, cwd: '/example/work'})
  await clock.advance(1500)
  return {out, incoming, received, fifoCalls, usageCalls, identityCalls, processCalls}
}

test('local idle session accepts one exact ephemeral command', async ($, on) => {
  const {out, incoming} = await roundTrip($, on, 'ok')
  expect(out.length).toBe(1)
  expect(out[0].id).toBe(id)
  expect(out[0].canSend).toBe(true)
  expect(out[0].rate_limits.five_hour.resets_at).toBe(4070908800)
  expect(out[0].rate_limits.seven_day.used_percentage).toBe(40)
  expect(Object.keys(out[0].rate_limits)).toEqual(['five_hour', 'seven_day'])
  expect(incoming).toEqual(['Run tests.'])
})

test('observation reports only status, never identity, limits, processes or FIFO', async ($, on) => {
  const {out, incoming, received, fifoCalls, usageCalls, identityCalls, processCalls} = await roundTrip($, on, 'observe')
  expect(Object.keys(out[0]).sort()).toEqual(['at','canSend','id','kind','status'])
  expect(processCalls).toBe(0)
  expect(out[0].status).toBe('idle')
  expect(out[0].canSend).toBe(false)
  expect([received, fifoCalls, usageCalls, identityCalls]).toEqual([false,0,0,0])
  expect(incoming).toEqual([])
})

test('invalid heartbeat never enables a lease or reads account state', async ($, on) => {
  const {out, incoming, received, fifoCalls, usageCalls, identityCalls} = await roundTrip($, on, 'invalid')
  expect(out).toEqual([])
  expect(incoming).toEqual([])
  expect([received, fifoCalls, usageCalls, identityCalls]).toEqual([false,0,0,0])
})

test('permission prompts never consume commands', async ($, on) => {
  const {out, incoming, received} = await roundTrip($, on, 'approval')
  expect(out[0].waitingFor).toBe('permission prompt')
  expect(received).toBe(false)
  expect(incoming).toEqual([])
})

for (const mode of ['offline', 'remote', 'busy', 'switched', 'stale', 'expired', 'disarmed']) {
  test(mode + ' never dispatches', async ($, on) => {
    const {out, incoming, received} = await roundTrip($, on, mode)
    expect(incoming).toEqual([])
    const skip = mode === 'remote' || mode === 'offline'
    expect(received).toBe(!skip)
    expect(out.length).toBe(skip ? 0 : 1)
  })
}

async function monitoring($, on) {
  const clock = mock.clock(on, {now: Date.now()})
  mock.env(on, {HOME: '/mock'})
  const state = {last: {}, count: 0, identity: 'first-account', spent: 12, reset: clock.now()+2500}
  on('session.start', () => ({cwd: '/mock'}))
  on('session.id', () => ({value: id}))
  on('session.info', () => ({value: {platform: 'macos', state: {status: 'idle'}}}))
  on('session.identity', () => ({value: {kind: 'claude.ai', accountId: state.identity}}))
  on('session.usage', () => ({value: {rateLimits: [
    {kind: 'five_hour', percentUsed: 12, resetsAt: new Date(state.reset).toISOString()},
    {kind: 'seven_day', percentUsed: state.spent}
  ]}}))
  on('fs.stat', () => ({value: {mtimeMs: clock.now(), isLink: false}}))
  on('fs.read', () => ({value: generation}))
  on('fs.exists', () => ({value: false}))
  on('fs.write', ($, e) => {
    state.last = JSON.parse(e.text)
    state.count += 1
    return {value: {isSet: true, version: 1}}
  })
  on('process.run', () => ({value: {exitCode: 0, stdout: lease, stderr: ''}}))
  on('turn.complete', () => ({text: ''}))
  on('command.run', () => ({text: 'unchanged'}))
  await $.session.start({surface: 'terminal', isInteractive: true, cwd: '/mock'})
  await clock.advance(1500)
  return {clock, state}
}

test('renderer ticks and window resets never refresh an old report', async ($, on) => {
  const {clock, state} = await monitoring($, on)
  const stamp = state.last.quotaAt
  expect(stamp).toBe(clock.now()/1000)
  expect(state.last.rate_limits.five_hour.used_percentage).toBe(12)
  await clock.advance(1500)
  expect(state.last.quotaAt).toBe(stamp)
  expect(state.last.at).toBeGreaterThan(stamp)
  expect(Object.keys(state.last.rate_limits)).toEqual(['seven_day'])
  await clock.advance(600000)
  expect(state.count).toBe(402)
  expect(state.last.rate_limits).toEqual({})
  state.spent = 13
  await clock.advance(1500)
  expect(state.last.quotaAt).toBe(clock.now()/1000)
  expect(state.last.rate_limits.seven_day.used_percentage).toBe(13)
})

test('switching accounts requires a fresh main answer, no identifiers are exported', async ($, on) => {
  const {clock, state} = await monitoring($, on)
  expect(JSON.stringify(state.last).includes(state.identity)).toBe(false)
  state.identity = 'second-account'
  await clock.advance(1500)
  expect(state.last.rate_limits).toEqual({})
  expect(state.last.invalidatedAt).toBe(clock.now()/1000)
  expect(JSON.stringify(state.last).includes(state.identity)).toBe(false)
  const answer = {reason:'answer', isAborted:false, durationMs:10, answer:'', turnId:'turn',
                  usage:{input_tokens:1,output_tokens:1,cache_creation_input_tokens:0,cache_read_input_tokens:0}}
  await clock.advance(10)
  await $.turn.complete({...answer, agentId:'nested'})
  await clock.advance(1500)
  expect(state.last.rate_limits).toEqual({})
  await $.turn.complete(answer)
  await clock.advance(1500)
  expect(state.last.rate_limits.seven_day.used_percentage).toBe(12)
  await $.command.run({command:'logout', args:''})
  await clock.advance(1500)
  expect(state.last.rate_limits).toEqual({})
})
