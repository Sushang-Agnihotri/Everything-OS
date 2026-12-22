import { useState } from 'react'
import { Star, X } from 'lucide-react'
import { TEMPLATES } from './templates'
import { api, type Task, type TaskRow, type Tool } from './api'
import { Attach, Empty, Err, Field, Status, Table, TaskView, ToolCard, useAction, useLoad } from './ui'

const EXAMPLES = ['Organize my Downloads folder by file type and year', 'Find duplicate files in my Documents folder', 'Find 20 furniture manufacturers and prepare an Excel file', 'Monitor https://example.com for changes']

const go = (hash: string) => { location.hash = hash }

export function Command() {
  const [text, setText] = useState('')
  const [files, setFiles] = useState<string[]>([])
  const [runs, setRuns] = useState<{ id: string; planner?: string }[]>([])
  const settings = useLoad<any>('/settings')
  const [follow, setFollow] = useState(true)
  const { busy, error, run } = useAction()
  const saved: string[] = settings.data?.saved ?? []
  const keep = (list: string[]) => run(async () => { await api('/settings/saved', 'PUT', { saved: list }); settings.reload() })
  // only a finished task has a result to follow on from
  const lastDone = async () => (await api<Task>('/tasks/' + runs[0].id)).steps.some(s => s.status === 'completed') ? runs[0].id : undefined
  const submit = () => text.trim() && run(async () => {
    const t = await api<Task>('/plan', 'POST', { text, files, previous: follow && runs.length ? await lastDone() : undefined })
    setRuns(r => [{ id: t.id, planner: t.planner }, ...r]); setText(''); setFiles([])
  })
  const saveAutomation = (t: Task) => run(async () => {
    await api('/workflows', 'POST', { name: t.title, steps: t.steps.map(s => ({ tool: s.tool, title: s.title, args: s.template, only_if: s.only_if })) })
    go('automations')
  })
  return (
    <>
      <form className="command" onSubmit={e => { e.preventDefault(); submit() }}>
        <textarea aria-label="What should I do?" rows={3} value={text} placeholder="Tell it what to do" onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }} />
        <div className="row spread">
          <div className="row">
            <Attach onDone={p => setFiles(f => [...f, ...p])} />
            {text.trim() && !saved.includes(text.trim()) && <button type="button" onClick={() => keep([text.trim(), ...saved])}><Star size={14} />Save instruction</button>}
          </div>
          <button className="primary" disabled={busy || !text.trim()}>{busy ? 'Planning…' : 'Plan and run'}</button>
        </div>
        {files.length > 0 && <div className="row">{files.map(f => <button type="button" className="chip" key={f} title="Remove" onClick={() => setFiles(files.filter(x => x !== f))}>{f.split(/[\\/]/).pop()}<X size={12} /></button>)}</div>}
        {runs.length > 0 && <label className="check"><input type="checkbox" checked={follow} onChange={e => setFollow(e.target.checked)} />Let "that" mean the last result, for example: save that as a PDF</label>}
        <Err text={error} />
      </form>
      {!runs.length && (
        <div className="suggestions">
          {saved.map(s => <span className="row" key={s}><button onClick={() => setText(s)}><Star size={13} />{s}</button><button aria-label="Remove saved instruction" onClick={() => keep(saved.filter(x => x !== s))}><X size={13} /></button></span>)}
          {EXAMPLES.map(e => <button key={e} onClick={() => setText(e)}>{e}</button>)}
        </div>
      )}
      {runs.map(r => <div key={r.id}>{r.planner && <p className="muted">Planned by {r.planner === 'ai' ? 'your AI model' : 'built-in rules (no AI model set up)'}</p>}<TaskView id={r.id} onSave={saveAutomation} /></div>)}
    </>
  )
}

function TaskList({ rows }: { rows: TaskRow[] }) {
  if (!rows.length) return <Empty>Nothing has run yet. Give it an instruction.</Empty>
  return <ul className="list">{rows.map(t => <li key={t.id}><button onClick={() => go('history/' + t.id)}><span>{t.title}</span><small>{new Date(t.created * 1000).toLocaleString()}</small><Status s={t.status} /></button></li>)}</ul>
}

const remember = (k: string, v?: string) => { try { if (v !== undefined) localStorage.setItem(k, v); return localStorage.getItem(k) } catch { return null } }

function Welcome() {
  const [hidden, setHidden] = useState(remember('eos-welcome') === 'hidden')
  if (hidden) return null
  return (
    <section className="welcome">
      <h2>Getting started</h2>
      <ol>
        <li><a href="#settings">Check which folders it may touch</a>. It starts with Documents, Downloads and Desktop.</li>
        <li><a href="#settings">Connect an AI model</a> if you want free-form instructions. Everything else works without one.</li>
        <li><a href="#automations">Pick a ready-made automation</a>, or type an instruction above.</li>
      </ol>
      <button onClick={() => { remember('eos-welcome', 'hidden'); setHidden(true) }}>Hide this</button>
    </section>
  )
}

export function Home() {
  const { data, error } = useLoad<any>('/status', 4000)
  const [permission, setPermission] = useState(typeof Notification === 'undefined' ? 'denied' : Notification.permission)
  const count = (k: string[]) => k.reduce((n, s) => n + (data?.counts[s] ?? 0), 0)
  return (
    <>
      <Command />
      <Welcome />
      <Err text={error} />
      {data && <>
        <dl className="tallies">
          {[['Active', count(['queued', 'running'])], ['Waiting for you', count(['waiting_approval'])], ['Done', count(['completed'])], ['Failed', count(['failed'])], ['Scheduled', data.schedules]].map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
        <div className="columns">
          <section><h2>Recent activity</h2><TaskList rows={data.recent} />
            {data.notifications.length > 0 && <><h2>Notifications</h2><ul className="list">{data.notifications.map((n: any, i: number) => <li key={i}><button onClick={() => go(n.task ? 'history/' + n.task : 'history')}><span>{n.text}</span><small>{new Date(n.at * 1000).toLocaleString()}</small></button></li>)}</ul></>}
          </section>
          <aside>
            <h2>AI provider</h2>
            {data.providers.length ? data.providers.map((p: any) => <p key={p.id}>{p.id}: {p.model}</p>) : <p>None set up. Simple commands and all the forms still work. <a href="#settings">Set up a model</a></p>}
            {permission === 'default' && <p><button onClick={() => Notification.requestPermission().then(setPermission)}>Turn on desktop notifications</button></p>}
            <h2>Connected</h2>
            <p>Email: {data.integrations.email ? 'yes' : <a href="#email">set up</a>}</p>
            <p>Plugins: {data.integrations.plugins.join(', ') || <a href="#plugins">none enabled</a>}</p>
            <p>OCR: {data.integrations.ocr ? 'Tesseract found' : 'Tesseract not installed'}</p>
            <h2>Resources</h2>
            <p>App data {data.resources.data_mb} MB, {data.resources.disk_free_gb} GB free</p>
            <p>CPU time used {data.resources.cpu_seconds}s of {data.resources.cpu_count} cores</p>
          </aside>
        </div>
      </>}
    </>
  )
}

export function ToolPage({ modules }: { modules: string[] }) {
  const { data, error } = useLoad<Tool[]>('/tools')
  return <><Err text={error} />{data?.filter(t => modules.includes(t.name.split(/[._]/)[0]) || modules.includes(t.module)).map(t => <ToolCard key={t.name} tool={t} />)}</>
}

export function History({ id }: { id?: string }) {
  const tasks = useLoad<TaskRow[]>('/tasks', 4000)
  const audit = useLoad<any[]>('/audit')
  if (id) return <><button onClick={() => go('history')}>Back to all tasks</button><TaskView key={id} id={id} /></>
  return (
    <>
      <Err text={tasks.error} />
      {tasks.data && <TaskList rows={tasks.data} />}
      <details onToggle={audit.reload}><summary>Audit log</summary>{audit.data && <p><button onClick={() => {
        const csv = ['time,event,detail', ...audit.data!.map(a => [new Date(a.at * 1000).toISOString(), a.event, a.detail].map(v => `"${String(v).replace(/^([=+\-@])/, "'$1").replace(/"/g, '""')}"`).join(','))].join('\n')
        const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([csv], { type: 'text/csv' })), download: 'everything-os-audit.csv' })
        link.click()
        URL.revokeObjectURL(link.href)
      }}>Export as CSV</button></p>}
      {audit.data && <Table rows={audit.data.map(a => ({ time: new Date(a.at * 1000).toLocaleString(), event: a.event, detail: a.detail }))} />}</details>
    </>
  )
}

type Draft = { id?: string; name: string; steps: { tool: string; title?: string; args: Record<string, any>; only_if: string }[] }

export function Automations() {
  const tools = useLoad<Tool[]>('/tools')
  const flows = useLoad<Draft[]>('/workflows')
  const [draft, setDraft] = useState<Draft>()
  const [taskId, setTaskId] = useState('')
  const { busy, error, run } = useAction()
  const [dragged, setDragged] = useState<number>()
  const move = (from: number, to: number) => setDraft(d => {
    if (!d || from === to || to < 0 || to >= d.steps.length) return d
    const steps = [...d.steps]
    steps.splice(to, 0, ...steps.splice(from, 1))
    return { ...d, steps }
  })
  const patch = (i: number, p: Partial<Draft['steps'][number]>) => setDraft(d => d && { ...d, steps: d.steps.map((s, j) => j === i ? { ...s, ...p } : s) })
  return (
    <>
      <div className="row">
        <button className="primary" onClick={() => setDraft({ name: '', steps: [{ tool: 'web.research', args: {}, only_if: '' }] })}>New automation</button>
        <a href="#scheduler">Set when it runs</a>
      </div>
      <Err text={error || flows.error} />
      {!draft && <>
        <h2>Start from a ready-made one</h2>
        <div className="suggestions">{TEMPLATES.map(t => <button key={t.name} title={t.hint} onClick={() => setDraft(JSON.parse(JSON.stringify({ name: t.name, steps: t.steps })))}>{t.name}</button>)}</div>
        <h2>Yours</h2>
      </>}
      {draft && TEMPLATES.find(t => t.name === draft.name) && <p>{TEMPLATES.find(t => t.name === draft.name)!.hint}</p>}
      {draft && (
        <form className="builder" onSubmit={e => { e.preventDefault(); run(async () => { await api('/workflows', 'POST', draft); setDraft(undefined); flows.reload() }) }}>
          <label><span>Name</span><input required value={draft.name} onChange={e => setDraft({ ...draft, name: e.target.value })} /></label>
          <p className="muted">Steps run top to bottom. Use {'{{step1.text}}'}, {'{{step1.rows}}'} or {'{{step1.file}}'} to pass a result on, and {'{{new_file}}'} in folder-triggered automations.</p>
          <ol className="route">
            {draft.steps.map((s, i) => {
              const tool = tools.data?.find(t => t.name === s.tool)
              return (
                <li key={i} className="pending" onDragOver={e => e.preventDefault()} onDrop={() => { if (dragged !== undefined) move(dragged, i); setDragged(undefined) }}>
                  <div className="row">
                    <span className="grip" draggable title="Drag to reorder" onDragStart={e => { e.dataTransfer.setData('text/plain', String(i)); setDragged(i) }}>⠿</span>
                    <select aria-label={`Step ${i + 1} action`} value={s.tool} onChange={e => patch(i, { tool: e.target.value, args: {}, title: undefined })}>{tools.data?.map(t => <option key={t.name} value={t.name}>{t.title}</option>)}</select>
                    <button type="button" onClick={() => setDraft({ ...draft, steps: draft.steps.filter((_, j) => j !== i) })}>Remove step</button>
                    <button type="button" disabled={i === 0} onClick={() => move(i, i - 1)}>Move up</button>
                    <button type="button" disabled={i === draft.steps.length - 1} onClick={() => move(i, i + 1)}>Move down</button>
                  </div>
                  {tool?.params.map(p => <Field key={s.tool + p.name} p={p.type === 'int' ? { ...p, type: 'string' } : p} value={s.args[p.name]} set={v => patch(i, { args: { ...s.args, [p.name]: v } })} />)}
                  {i > 0 && <label><span>Condition (optional): run only if this is not empty or false</span><input value={s.only_if} placeholder="{{step1.changed}}" onChange={e => patch(i, { only_if: e.target.value })} /></label>}
                </li>
              )
            })}
          </ol>
          <div className="row">
            <button type="button" onClick={() => setDraft({ ...draft, steps: [...draft.steps, { tool: 'documents.report', args: {}, only_if: '' }] })}>Add step</button>
            <button className="primary" disabled={busy}>Save automation</button>
            <button type="button" onClick={() => setDraft(undefined)}>Discard</button>
          </div>
        </form>
      )}
      {flows.data?.length === 0 && !draft && <Empty>No automations yet. Create one here, or save a finished task from the Assistant.</Empty>}
      <ul className="list">
        {flows.data?.map(w => (
          <li key={w.id}>
            <div className="row spread">
              <span>{w.name} <small>{w.steps.length} step(s)</small></span>
              <span className="row">
                <button disabled={busy} onClick={() => run(async () => setTaskId((await api(`/workflows/${w.id}/run`, 'POST')).id))}>Run now</button>
                <button onClick={() => setDraft(JSON.parse(JSON.stringify(w)))}>Edit</button>
                <button onClick={() => confirm(`Delete "${w.name}" and its schedules?`) && run(async () => { await api('/workflows/' + w.id, 'DELETE'); flows.reload() })}>Delete</button>
              </span>
            </div>
          </li>
        ))}
      </ul>
      {taskId && <TaskView key={taskId} id={taskId} />}
    </>
  )
}

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export function Scheduler() {
  const flows = useLoad<any[]>('/workflows')
  const list = useLoad<any[]>('/schedules', 5000)
  const [s, setS] = useState<any>({ kind: 'daily', time: '09:00', weekday: 4, day: 1, minutes: 60, trusted: false })
  const { busy, error, run } = useAction()
  const set = (k: string) => (e: { target: { value: string } }) => setS({ ...s, [k]: e.target.value })
  const name = (id: string) => flows.data?.find(w => w.id === id)?.name ?? id
  const when = (x: any) => x.kind === 'daily' ? `Every day at ${x.time}` : x.kind === 'weekly' ? `Every ${DAYS[x.weekday]} at ${x.time}` : x.kind === 'monthly' ? `Monthly on day ${x.day} at ${x.time}` : x.kind === 'interval' ? `Every ${x.minutes} minutes` : x.kind === 'once' ? `Once at ${x.at}` : `When a file arrives in ${x.folder}`
  return (
    <>
      <p className="muted">Schedules run while Everything OS is running. A missed time runs once at the next start.</p>
      {flows.data?.length === 0 ? <Empty>First <a href="#automations">create an automation</a>, then schedule it here.</Empty> : (
        <form onSubmit={e => { e.preventDefault(); run(async () => { await api('/schedules', 'POST', { ...s, workflow_id: s.workflow_id || flows.data![0].id, weekday: +s.weekday, day: +s.day, minutes: +s.minutes }); list.reload() }) }}>
          <label><span>Automation</span><select value={s.workflow_id} onChange={set('workflow_id')}>{flows.data?.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
          <label><span>Runs</span><select value={s.kind} onChange={set('kind')}><option value="once">Once</option><option value="interval">Every few minutes</option><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="new_file">When a file arrives</option></select></label>
          {s.kind === 'once' && <label><span>Date and time</span><input type="datetime-local" required onChange={set('at')} /></label>}
          {s.kind === 'interval' && <label><span>Minutes between runs</span><input type="number" min="1" value={s.minutes} onChange={set('minutes')} /></label>}
          {s.kind === 'weekly' && <label><span>Day</span><select value={s.weekday} onChange={set('weekday')}>{DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}</select></label>}
          {s.kind === 'monthly' && <label><span>Day of month (1 to 28)</span><input type="number" min="1" max="28" value={s.day} onChange={set('day')} /></label>}
          {['daily', 'weekly', 'monthly'].includes(s.kind) && <label><span>Time</span><input type="time" value={s.time} onChange={set('time')} /></label>}
          {s.kind === 'new_file' && <label><span>Folder to watch</span><input required value={s.folder ?? ''} onChange={set('folder')} /></label>}
          <label className="check"><input type="checkbox" checked={s.trusted} onChange={e => setS({ ...s, trusted: e.target.checked })} />Let it change files without asking (sending and web actions still ask)</label>
          <div><button className="primary" disabled={busy || !flows.data?.length}>Add schedule</button></div>
        </form>
      )}
      <Err text={error || list.error} />
      {list.data?.length === 0 && <Empty>No schedules.</Empty>}
      <ul className="list">
        {list.data?.map(x => (
          <li key={x.id}>
            <div className="row spread">
              <span>{name(x.workflow_id)} <small>{when(x)}{x.paused ? ', paused' : x.next_run ? `, next ${new Date(x.next_run).toLocaleString()}` : ''}</small><Err text={x.error ?? ''} /></span>
              <span className="row">
                <button onClick={() => run(async () => { await api(`/schedules/${x.id}/toggle`, 'POST'); list.reload() })}>{x.paused ? 'Resume' : 'Pause'}</button>
                <button onClick={() => confirm('Delete this schedule?') && run(async () => { await api('/schedules/' + x.id, 'DELETE'); list.reload() })}>Delete</button>
              </span>
            </div>
          </li>
        ))}
      </ul>
    </>
  )
}
