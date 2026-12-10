;(function () {
  const root = document.documentElement
  const buttons = document.querySelectorAll('[data-theme-choice]')
  const sync = () => {
    const cur = root.dataset.theme || 'system'
    buttons.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.themeChoice === cur)))
  }
  buttons.forEach(b => b.addEventListener('click', () => {
    const t = b.dataset.themeChoice
    if (t === 'system') delete root.dataset.theme
    else root.dataset.theme = t
    try {
      if (t === 'system') localStorage.removeItem('factory-theme')
      else localStorage.setItem('factory-theme', t)
    } catch (e) {}
    sync()
  }))
  sync()
})()
const POLL_MS = 2000 // fallback polling while the live stream is down
const SAFETY_POLL_MS = 30000 // belt and braces while it is up
const COLUMNS = [
  { label: 'Intake', who: 'intake · fable', stages: ['intake', 'needs-info'] },
  { label: 'Spec', who: 'spec-writer · opus', stages: ['spec'] },
  { label: 'Plan', who: 'planner · plan reviewer', stages: ['plan'] },
  { label: 'Build', who: 'builder · gate', stages: ['build', 'gate'] },
  { label: 'Review', who: 'routed reviewers', stages: ['review'] },
  { label: 'Approve', who: 'approver · merge', stages: ['approve', 'merging'] },
  { label: 'Needs human', who: 'you', stages: ['needs-human'], cls: 'human' },
  { label: 'Done', who: 'merged · rejected', stages: ['merged', 'rejected'], cls: 'merged-col' },
]
const STAGES = new Set(COLUMNS.flatMap((c) => c.stages))
const LIVE = new Set(['intake', 'spec', 'plan', 'build', 'gate', 'review', 'approve', 'merging'])
const SHORT = { code: 'code', ux: 'ux', ui: 'ui', security: 'sec' }

const $ = (id) => document.getElementById(id)
const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])

let jobs = []
let lastRender = ''
// Board columns the user collapsed, by label; kept in localStorage "factory-collapsed".
const collapsed = new Set((() => {
  try { return JSON.parse(localStorage.getItem('factory-collapsed')) || [] } catch { return [] }
})())
const roundCache = new Map() // "<job>/<n>" -> verdicts of a finished round
let openJobId = null
let openPath = null
let openText = null

async function fetchText(url) {
  const res = await fetch(url, { cache: 'no-store' })
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`)
  return res.text()
}

// Job files live under api/jobs/<id>/files/<path>. Paths come from the API, so
// encode each segment rather than trusting them as URL text.
function fileUrl(id, path = '') {
  return `api/jobs/${encodeURIComponent(id)}/files/${path.split('/').filter(Boolean).map(encodeURIComponent).join('/')}`
}

// First line of a job file, or null if it does not exist (yet).
async function fetchFirst(id, path) {
  try { return (await fetchText(`${fileUrl(id, path)}?first=1`)).split('\n')[0].trim() } catch { return null }
}

// ---- Board ---------------------------------------------------------------

function verdictOf(line) {
  if (line === null) return 'pending'
  const m = line.match(/^(?:VERDICT|GATE):\s*(PASS|CHANGES|FAIL)$/)
  return m ? m[1] : 'invalid'
}

// A round's verdicts come from its files: the gate first, then each routed reviewer.
async function roundVerdicts(job, n) {
  const key = `${job.id}/${n}`
  if (roundCache.has(key)) return roundCache.get(key)
  const dir = `round-${n}/`
  const v = { gate: verdictOf(await fetchFirst(job.id, dir + 'checks.md')), reviews: {} }
  if (v.gate === 'PASS') {
    await Promise.all(Object.keys(job.agents?.reviewers || {}).map(async (r) => {
      v.reviews[r] = verdictOf(await fetchFirst(job.id, `${dir}review-${r}.md`))
    }))
  }
  const settled = v.gate === 'FAIL' || (v.gate === 'PASS' && Object.values(v.reviews).every((x) => x === 'PASS' || x === 'CHANGES'))
  if (settled && n < job.round) roundCache.set(key, v)
  return v
}

function chip(label, v, waiting, title, extra = '') {
  const cls = ['PASS', 'CHANGES', 'FAIL'].includes(v) ? v : v === 'pending' ? (waiting ? 'wait' : '') : 'bad'
  return `<span class="chip ${extra} ${cls}" title="${esc(title)}: ${esc(v)}">${esc(label)}</span>`
}

function roundRow(job, n, v) {
  const current = n === job.round
  const cells = [chip('gate', v.gate, current && job.stage === 'gate', 'gate', 'gate')]
  if (v.gate === 'PASS') {
    for (const r of Object.keys(job.agents.reviewers)) {
      cells.push(chip(SHORT[r] || r, v.reviews[r], current && job.stage === 'review', r))
    }
  }
  return `<div class="round"><span class="r">R${n}</span>${cells.join('')}</div>`
}

function elapsed(job) {
  const end = job.ended ? new Date(job.ended) : new Date()
  const min = Math.max(0, Math.floor((end - new Date(job.started)) / 60000))
  return min >= 60 ? `${Math.floor(min / 60)}h${String(min % 60).padStart(2, '0')}m` : `${min}m`
}

// The example jobs keep their issue and PR numbers but have no URLs.
const link = (url, text) =>
  url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${text}</a>` : `<span>${text}</span>`

function links(job) {
  const out = [link(job.issue_url, `issue #${job.issue}`)]
  if (job.pr) out.push(link(job.pr_url, `PR #${job.pr}`))
  return out.join('')
}

function card(job, rounds) {
  const live = LIVE.has(job.stage)
  const human = job.stage === 'needs-human'
  const done = job.stage === 'merged' || job.stage === 'rejected'
  const [num, ...slug] = job.id.split('-')
  const flag = human ? '<span class="flag">your call</span>'
    : job.stage === 'needs-info' ? '<span class="flag wait">asked author</span>'
    : job.stage === 'rejected' ? '<span class="flag wait">rejected</span>' : ''
  const risk = job.intake?.risk
  const needsHuman = human && job.stage === 'needs-human' && risk === 'high' && job.round === 1
  const meta = [
    risk ? `<span class="risk-${esc(risk)}">${esc(risk)}</span>` : '',
    `<span>$${Number(job.cost_usd).toFixed(2)}</span>`,
    `<span>${elapsed(job)}</span>`,
  ].join('')
  return `
    <article class="card ${live ? 'live' : ''} ${human ? 'human' : ''} ${done ? 'done' : ''} ${job.stage}"
             data-job="${esc(job.id)}" tabindex="0">
      <div class="card-top">
        ${live ? '<span class="pulse" aria-label="running"></span>' : ''}
        <span class="num">${esc(num)} · ${esc(slug.join('-'))}</span>
        ${flag}
      </div>
      <p class="feature">${esc(job.title)}</p>
      <div class="links">${links(job)}</div>
      ${needsHuman ? '<div class="hint">high risk: approve the plan with /factory &lt;anything&gt;</div>' : ''}
      ${rounds.length ? `<div class="rounds">${rounds.join('')}</div>` : ''}
      <div class="meta">${meta}</div>
      ${human ? `<div class="hint">${job.pr ? `merge PR #${job.pr} to approve<br>` : ''}or give feedback: /factory &lt;anything&gt;</div>` : ''}
    </article>`
}

// Plan stage: plan.md and plan-review.md, only for jobs that reached it.
async function planInfo(job) {
  const reached = ['plan', 'build', 'gate', 'review', 'approve', 'merging', 'merged'].includes(job.stage) || job.round > 0
  const plan = reached ? await fetchFirst(job.id, 'plan.md') : null
  if (plan === null && job.stage !== 'plan') return ''
  const review = verdictOf(await fetchFirst(job.id, 'plan-review.md'))
  const waiting = job.stage === 'plan'
  const cells = [chip('plan', plan === null ? 'pending' : 'PASS', waiting && plan === null, 'plan.md', 'gate'),
                 chip('review', review, waiting && plan !== null, 'plan review')]
  return `<div class="round"><span class="r">P</span>${cells.join('')}</div>`
}

async function render() {
  const problems = []
  const cards = new Map(COLUMNS.map((c) => [c, []]))
  for (const job of jobs) {
    if (!STAGES.has(job.stage)) { problems.push(`Job ${job.id} has unknown stage "${job.stage}"`); continue }
    const rounds = []
    const plan = await planInfo(job)
    if (plan) rounds.push(plan)
    for (let n = 1; n <= job.round; n++) rounds.push(roundRow(job, n, await roundVerdicts(job, n)))
    cards.get(COLUMNS.find((c) => c.stages.includes(job.stage))).push(card(job, rounds))
  }
  // Newest first within a column.
  const html = COLUMNS.map((c) => {
    const shut = collapsed.has(c.label)
    return `
    <section class="col ${c.cls || ''}${shut ? ' collapsed' : ''}">
      <div class="col-head">
        <button type="button" class="col-toggle" data-col="${esc(c.label)}" aria-expanded="${!shut}"
                title="${shut ? 'Expand' : 'Collapse'} ${esc(c.label)}">
          <span class="caret" aria-hidden="true">▾</span>
          <h2>${c.label}</h2><span class="who">${c.who}</span>
          <span class="count">${cards.get(c).length || ''}</span>
        </button>
      </div>
      <div class="cards">${cards.get(c).reverse().join('') || '<div class="empty">—</div>'}</div>
    </section>`
  }).join('')
  const banner = problems.map((p) => `<div class="banner">${esc(p)}</div>`).join('')
  if (html + banner !== lastRender) {
    lastRender = html + banner
    $('board').style.setProperty('--cols', COLUMNS
      .map((c) => collapsed.has(c.label) ? '40px' : 'minmax(200px, 1fr)').join(' '))
    $('board').innerHTML = html
    $('banner').innerHTML = banner
  }
  const running = jobs.filter((j) => LIVE.has(j.stage)).length
  const cost = jobs.reduce((sum, j) => sum + Number(j.cost_usd), 0)
  $('totals').textContent = `${running} running · Total cost  $${cost.toFixed(2)}`
  // $('totals').textContent = `${running} running · $${cost.toFixed(2)} API-equivalent`
}

async function fetchJson(url) {
  try { return JSON.parse(await fetchText(url)) } catch { return null }
}

function ago(iso) {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000))
  return m < 60 ? `${m}m ago` : m < 2880 ? `${Math.round(m / 60)}h ago` : `${Math.round(m / 1440)}d ago`
}

// Closing the loop: retro cadence, last eval run, last triage run.
async function renderLoop() {
  const every = 5
  const loop = (await fetchJson('api/loop')) || {}
  const seen = loop.retro_seen || []
  const pending = jobs.filter((j) => j.stage === 'merged' && !seen.includes(j.id)).length
  const ev = loop.evals || null
  const tr = loop.triage || null
  const repo = $('repo').textContent
  const parts = [
    `<span><b>Retro</b><span class="${pending >= every ? 'warn' : ''}">${pending}/${every} merged since last${pending >= every ? ' · due' : ''}</span></span>`,
    ev
      ? `<span><b>Evals</b><span class="${100 * ev.passed / ev.total >= ev.min_pass ? 'ok' : 'bad'}">${ev.passed}/${ev.total} passed</span> · ${ago(ev.at)}</span>`
      : '<span><b>Evals</b>never run</span>',
    tr
      ? `<span><b>Triage</b>${tr.filed} filed of ${tr.seen} incidents · ${ago(tr.at)}</span>`
      : '<span><b>Triage</b>never run</span>',
    repo ? `<span><b>CI</b><a href="https://github.com/${esc(repo)}/actions" target="_blank" rel="noopener">actions</a></span>` : '',
  ]
  const html = parts.join('')
  if (html !== $('loop').innerHTML) $('loop').innerHTML = html
}

// Every box of the AI-native SDLC diagram and the factory part that covers it.
// `start` boxes have no prerequisites; `dep` boxes build on earlier ones.
const SDLC = [
  ['Plan', [['Capture intent', 'intake agent reads the issue', 'start']]],
  ['Design', [['Requirements & design', 'spec.md with a Design section', 'dep']]],
  ['Build', [
    ['CLAUDE.md', 'AGENTS.md project memory', 'start'],
    ['Skills', '.claude/skills/factory', 'start'],
    ['Subagents', 'intake, planner, builder, reviewers, approver, retro', 'dep'],
    ['Plan mode', 'plan.md + plan review before build', 'start'],
  ]],
  ['Test', [
    ['Feedback loop', 'checks.sh gate + review rounds', 'start'],
    ['Evals', 'factory/evals golden cases', 'dep'],
  ]],
  ['Deploy', [
    ['Hooks', 'factory/hooks, .claude/settings.json', 'start'],
    ['PR review', 'code, security, ux, ui reviewers + approver', 'dep'],
    ['CI/CD', 'GitHub Actions + ArgoCD', 'dep'],
  ]],
  ['Maintain', [['Closing the loop', 'retro agent + triage from DogDock incidents', 'dep']]],
]

function renderSdlc() {
  const html = SDLC.map(([phase, items]) => `
    <div class="phase"><h4>${phase}</h4>${items.map(([name, how, kind]) =>
      `<div class="item ${kind}"><b>${esc(name)}</b>${esc(how)}</div>`).join('')}</div>`).join('')
  $('sdlc-grid').innerHTML = html
}
renderSdlc()

// Repo name from the GitHub URLs that bin/job stores on each job (gh output).
function showRepo() {
  const el = $('repo')
  for (const j of jobs) {
    const m = /^https:\/\/github\.com\/([\w.-]+)\/([\w.-]+)\//.exec(j.issue_url || j.pr_url || '')
    if (!m) continue
    el.textContent = `${m[1]}/${m[2]}`
    el.href = `https://github.com/${m[1]}/${m[2]}`
    return
  }
}

let live = false // true while the SSE stream is connected
let polling = false
let again = false

async function poll() {
  // One refresh at a time; a change that lands mid-refresh queues exactly one more.
  if (polling) { again = true; return }
  polling = true
  const status = $('status')
  try {
    jobs = await loadJobs()
    showRepo()
    await render()
    await renderLoop()
    if (openJobId) await refreshDrawer()
    status.className = 'status'
    status.innerHTML = `<span class="dot"></span>${live ? 'live' : 'polling'} · ${new Date().toLocaleTimeString()}`
  } catch (err) {
    status.className = 'status error'
    status.innerHTML = `<span class="dot"></span>${esc(err.message)}`
  } finally {
    polling = false
    if (again) { again = false; poll() }
  }
}

// factory/bin/job writes each jobs/<id>/job.json; the backend lists them.
async function loadJobs() {
  const res = await fetchJson('api/jobs')
  if (!res) throw new Error('backend unreachable')
  return res.jobs
}

// Push updates: the backend sends "change" whenever job files change.
function connect() {
  const es = new EventSource('api/events')
  es.addEventListener('change', () => poll())
  es.onopen = () => { live = true; poll() }
  es.onerror = () => { live = false } // EventSource reconnects by itself
}

// ---- Drawer --------------------------------------------------------------

async function listFiles(id) {
  const res = await fetchJson(fileUrl(id))
  return res ? res.files : []
}

const ORDER = ['issue.md', 'intake.md', 'spec.md', 'plan.md', 'plan-review.md', 'build.md', 'decision.md', 'rejection.md']
const ROUND_ORDER = ['checks', 'review-code', 'review-security', 'review-ux', 'review-ui', 'merge-checks']

function fileRank(path) {
  if (ORDER.includes(path)) return [0, ORDER.indexOf(path), path]
  const round = path.match(/^round-(\d+)\/(.+)\.md$/)
  if (round) return [2, Number(round[1]) * 10 + ROUND_ORDER.indexOf(round[2]), path]
  return [1, 0, path] // intake-<k>.md, feedback-<k>.md
}

function sortFiles(files) {
  return files.sort((a, b) => {
    const [x, y] = [fileRank(a), fileRank(b)]
    return x[0] - y[0] || x[1] - y[1] || x[2].localeCompare(y[2])
  })
}

function tone(first) {
  if (/^(VERDICT:\s*PASS|GATE:\s*PASS|APPROVE|STATUS:\s*READY|DECISION:\s*ACCEPT)$/.test(first)) return 'good'
  if (/^(VERDICT:\s*CHANGES|DECISION:\s*NEEDS-INFO)$/.test(first)) return 'warn'
  if (/^(ESCALATE|REJECTED|STATUS:\s*BLOCKED|GATE:\s*FAIL|DECISION:\s*REJECT)$/.test(first)) return 'stop'
  return null
}

const firstLines = new Map()

async function refreshDrawer() {
  const job = jobs.find((j) => j.id === openJobId)
  if (!job) return
  $('d-num').textContent = `${job.id} · ${job.stage}${job.round ? ` · round ${job.round}` : ''} · $${Number(job.cost_usd).toFixed(2)} · ${elapsed(job)}`
  $('d-title').textContent = job.title
  $('d-links').innerHTML = links(job)

  const base = `${job.id}/`
  const entries = await listFiles(job.id) // [{path, first}], first line included
  const files = sortFiles(entries.map((e) => e.path))
  for (const e of entries) firstLines.set(base + e.path, e.first)
  if (!openPath || !files.includes(openPath)) openPath = files[0] || null

  let text = null
  if (openPath) text = await fetchText(fileUrl(job.id, openPath))

  let group = null
  $('d-files').innerHTML = files.map((f) => {
    const g = f.includes('/') ? f.split('/')[0].replace('round-', 'Round ') : 'Job'
    const head = g !== group ? `<div class="group">${esc(g)}</div>` : ''
    group = g
    const round = f.match(/^round-(\d+)\//)
    const name = round
      ? `<span class="rn">R${round[1]} </span>${esc(f.split('/')[1].replace(/^review-|\.md$/g, ''))}`
      : esc(f)
    const t = tone(firstLines.get(base + f) || '')
    return `${head}<button class="file ${f === openPath ? 'on' : ''}" data-file="${esc(f)}">
      <span class="v ${t || ''}"></span>${name}</button>`
  }).join('') || '<div class="empty">No files yet.</div>'

  if (text !== openText) {
    openText = text
    $('d-doc').innerHTML = text === null ? '<p class="note">Intake hasn’t written anything yet.</p>' : markdown(text)
  }
}

async function openDrawer(id) {
  openJobId = id
  openPath = null
  openText = undefined
  document.body.classList.add('open')
  try {
    await refreshDrawer()
  } catch (err) {
    $('d-doc').innerHTML = `<p class="note">${esc(err.message)}</p>`
  }
}

function closeDrawer() {
  openJobId = null
  document.body.classList.remove('open')
}

document.addEventListener('click', (e) => {
  if (e.target.closest('a')) return
  const colEl = e.target.closest('[data-col]')
  if (colEl) {
    const label = colEl.dataset.col
    if (!collapsed.delete(label)) collapsed.add(label)
    try { localStorage.setItem('factory-collapsed', JSON.stringify([...collapsed])) } catch {}
    lastRender = ''
    return render()
  }
  const cardEl = e.target.closest('[data-job]')
  if (cardEl) return openDrawer(cardEl.dataset.job)
  const fileEl = e.target.closest('[data-file]')
  if (fileEl) {
    openPath = fileEl.dataset.file
    openText = undefined
    $('d-doc').parentElement.scrollTop = 0
    return refreshDrawer()
  }
  if (e.target.closest('[data-close]')) closeDrawer()
})
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') return closeDrawer()
  const cardEl = e.target.closest?.('[data-job]')
  if (cardEl && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); openDrawer(cardEl.dataset.job) }
})

// ---- Markdown (just enough for the factory's files) ---------------------

function inline(s) {
  const codes = []
  s = esc(s).replace(/`([^`]+)`/g, (_, c) => `\u0000${codes.push(c) - 1}\u0000`)
  s = s
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>')
    .replace(/\[([^\]]+)\]\(((?:https?:\/\/|\.{0,2}\/|#)[^)\s]*)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[i]}</code>`)
}

// Every step's file has a `## Summary` of a few bullets; show it first, in a box.
function splitSummary(lines) {
  const start = lines.findIndex((l) => /^##\s+Summary\s*$/.test(l))
  if (start === -1) return { lines, summary: null }
  let end = start + 1
  while (end < lines.length && !/^#{1,2}\s/.test(lines[end])) end++
  return {
    lines: [...lines.slice(0, start), ...lines.slice(end)],
    summary: lines.slice(start + 1, end).join('\n'),
  }
}

function markdown(src) {
  const split = splitSummary(src.replace(/\r/g, '').split('\n'))
  const lines = split.lines
  let i = 0
  let html = ''
  const first = (lines[0] || '').trim()
  const t = tone(first)
  if (t) {
    html += `<div class="verdict ${t}">${esc(first)}</div>`
    i = 1
    // The rest of a KEY: value header block (intake.md, checks.md).
    const extra = []
    while (i < lines.length && /^[A-Z-]+:\s/.test(lines[i])) extra.push(lines[i++])
    if (extra.length) html += `<div class="head">${esc(extra.join('\n'))}</div>`
  }
  if (split.summary !== null) html += `<section class="summary"><h2>Summary</h2>${markdown(split.summary)}</section>`

  const isList = (l) => /^\s*([-*+]|\d+\.)\s+/.test(l)
  const isBlockStart = (l) => /^(#{1,6}\s|```|\s*>|\|)/.test(l) || isList(l)

  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) { i++; continue }

    if (line.startsWith('```')) {
      const body = []
      i++
      while (i < lines.length && !lines[i].startsWith('```')) body.push(lines[i++])
      i++
      html += `<pre><code>${esc(body.join('\n'))}</code></pre>`
      continue
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/)
    if (h) { const n = Math.min(h[1].length, 4); html += `<h${n}>${inline(h[2])}</h${n}>`; i++; continue }

    if (/^\s*>/.test(line)) {
      const body = []
      while (i < lines.length && /^\s*>/.test(lines[i])) body.push(lines[i++].replace(/^\s*>\s?/, ''))
      html += `<blockquote>${markdown(body.join('\n'))}</blockquote>`
      continue
    }
    if (line.startsWith('|')) {
      const rows = []
      while (i < lines.length && lines[i].startsWith('|')) rows.push(lines[i++])
      const cells = (r) => r.replace(/^\||\|$/g, '').split('|').map((c) => inline(c.trim()))
      const body = rows.filter((r) => !/^\|[\s:|-]+\|$/.test(r))
      html += '<table>' + body.map((r, n) => `<tr>${cells(r).map((c) => n ? `<td>${c}</td>` : `<th>${c}</th>`).join('')}</tr>`).join('') + '</table>'
      continue
    }
    if (isList(line)) {
      const ordered = /^\s*\d+\./.test(line)
      const items = []
      while (i < lines.length && (isList(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
        const l = lines[i++]
        if (isList(l)) items.push({ indent: l.match(/^\s*/)[0].length, text: l.replace(/^\s*([-*+]|\d+\.)\s+/, '') })
        else items[items.length - 1].text += ' ' + l.trim()
      }
      const lis = items.map(({ indent, text }) => {
        const task = text.match(/^\[([ xX])\]\s+(.*)$/)
        const style = indent ? ` style="margin-left:${indent * 0.6}em"` : ''
        return task
          ? `<li class="task ${task[1] === ' ' ? '' : 'done'}"${style}>${inline(task[2])}</li>`
          : `<li${style}>${inline(text)}</li>`
      }).join('')
      html += ordered ? `<ol>${lis}</ol>` : `<ul>${lis}</ul>`
      continue
    }
    const para = []
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) para.push(lines[i++])
    html += `<p>${inline(para.join(' '))}</p>`
  }
  return html
}

poll()
connect()
setInterval(() => { if (!live) poll() }, POLL_MS)
setInterval(poll, SAFETY_POLL_MS)
