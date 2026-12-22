import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Download, Paperclip } from 'lucide-react'
import { api, fileUrl, upload, type Param, type Step, type Task, type Tool } from './api'

/** Load data, optionally refreshing on an interval. */
export function useLoad<T>(path: string, every = 0) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const reload = useCallback(() => {
    api<T>(path).then(d => { setData(d); setError('') }).catch(e => setError(e.message))
  }, [path])
  useEffect(() => {
    setData(undefined)
    reload()
    if (!every) return
    const id = setInterval(reload, every)
    return () => clearInterval(id)
  }, [reload, every])
  return { data, error, reload }
}

/** Run an action once, keeping the button disabled and showing any failure. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError('')
    try { await fn() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }
  return { busy, error, run }
}

export const Err = ({ text }: { text: string }) => text ? <p className="error" role="alert">{text}</p> : null
export const Empty = ({ children }: { children: ReactNode }) => <p className="empty">{children}</p>

const WORDS: Record<string, string> = { waiting_approval: 'Needs approval', queued: 'Queued', running: 'Running', completed: 'Done', failed: 'Failed', cancelled: 'Cancelled', skipped: 'Skipped', pending: 'Waiting' }
export const Status = ({ s }: { s: string }) => <span className={'status ' + s}>{WORDS[s] ?? s}</span>

export function Table({ rows }: { rows: any[] }) {
  if (!rows.length) return <Empty>No rows.</Empty>
  const objects = rows.map(r => (r && typeof r === 'object' && !Array.isArray(r) ? r : { value: r }))
  const cols = [...new Set(objects.slice(0, 200).flatMap(r => Object.keys(r)))]
  const show = (v: any) => {
    const s = v == null ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v)
    return /^https?:\/\//.test(s) ? <a href={s} target="_blank" rel="noreferrer">{s}</a> : s
  }
  return (
    <div className="table">
      <table>
        <thead><tr>{cols.map(c => <th key={c}>{c.replace(/_/g, ' ')}</th>)}</tr></thead>
        <tbody>{objects.slice(0, 200).map((r, i) => <tr key={i}>{cols.map(c => <td key={c}>{show(r[c])}</td>)}</tr>)}</tbody>
      </table>
      {objects.length > 200 && <p className="muted">Showing 200 of {objects.length} rows.</p>}
    </div>
  )
}

export function Result({ value }: { value: any }) {
  if (value == null) return null
  const files: string[] = [...(value.files ?? []), value.file, value.undo_file].filter((f): f is string => typeof f === 'string' && /[\\/]/.test(f))
  const lists = Object.entries(value).filter(([k, v]) => Array.isArray(v) && !['files', 'log'].includes(k) && (v as any[]).length)
  const scalars = Object.entries(value).filter(([k, v]) => !['text', 'file', 'undo_file'].includes(k) && ['number', 'string', 'boolean'].includes(typeof v))
  return (
    <div className="result">
      {files.length > 0 && <div className="row">{files.map(f => <a className="btn" key={f} href={fileUrl(f)}><Download size={14} />{f.split(/[\\/]/).pop()}</a>)}</div>}
      {value.text && <pre className="prose">{value.text}</pre>}
      {scalars.length > 0 && <dl>{scalars.map(([k, v]) => <div key={k}><dt>{k.replace(/_/g, ' ')}</dt><dd>{String(v)}</dd></div>)}</dl>}
      {lists.map(([k, v]) => <details key={k} open={lists.length === 1}><summary>{k.replace(/_/g, ' ')} ({(v as any[]).length})</summary><Table rows={v as any[]} /></details>)}
    </div>
  )
}

function Gate({ step, taskId, done }: { step: Step; taskId: string; done: () => void }) {
  const { busy, error, run } = useAction()
  const decide = (a: string) => run(async () => { await api(`/tasks/${taskId}/${a}`, 'POST', { digest: step.digest }); done() })
  return (
    <div className="gate">
      <p><strong>{step.risk === 'external' ? 'This sends something off your computer or acts on a website.' : 'This changes files on your computer.'}</strong> Check the details before approving.</p>
      <dl>{Object.entries(step.args).map(([k, v]) => <div key={k}><dt>{k.replace(/_/g, ' ')}</dt><dd>{Array.isArray(v) ? v.join('\n') : String(v)}</dd></div>)}</dl>
      {step.preview?.moves && (step.preview.moves.length ? <><p>{step.preview.count} file(s) will move:</p><Table rows={step.preview.moves} /></> : <p>Nothing needs to move.</p>)}
      <div className="row">
        <button className="primary" disabled={busy} onClick={() => decide('approve')}>Approve and run</button>
        <button disabled={busy} onClick={() => decide('deny')}>Don't run</button>
      </div>
      <Err text={error} />
    </div>
  )
}

export function TaskView({ id, onSave }: { id: string; onSave?: (t: Task) => void }) {
  const [task, setTask] = useState<Task>()
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  const { run, error: actionError } = useAction()
  useEffect(() => {
    let stop = false, timer: number
    const poll = async () => {
      try {
        const t = await api<Task>('/tasks/' + id)
        if (stop) return
        setTask(t); setError('')
        if (t.status === 'queued' || t.status === 'running') timer = window.setTimeout(poll, 800)
      } catch (e) { setError((e as Error).message) }
    }
    poll()
    return () => { stop = true; clearTimeout(timer) }
  }, [id, tick])
  if (!task) return <><Err text={error} />{!error && <p className="muted">Loading task…</p>}</>
  const refresh = () => setTick(n => n + 1)
  const act = (a: string) => run(async () => { await api(`/tasks/${id}/${a}`, 'POST'); refresh() })
  const undoFiles = task.steps.filter(s => s.status === 'completed' && s.tool !== 'files.undo' && s.result?.undo_file).map(s => s.result.undo_file as string)
  const undo = () => run(async () => {
    const t = await api<Task>('/tasks', 'POST', { title: 'Undo: ' + task.title, steps: [...undoFiles].reverse().map(f => ({ tool: 'files.undo', args: { undo_file: f } })) })
    location.hash = 'history/' + t.id
  })
  return (
    <article className="sheet">
      <header>
        <h3>{task.title}</h3>
        <Status s={task.status} />
      </header>
      <ol className="route">
        {task.steps.map((s, i) => (
          <li key={i} className={s.status}>
            <div className="row spread"><span>{s.title}</span><Status s={s.status} /></div>
            {s.only_if && <p className="muted">Only if {s.only_if}</p>}
            <Err text={s.error} />
            {s.status === 'waiting_approval' && <Gate step={s} taskId={id} done={refresh} />}
            {s.status === 'completed' && <Result value={s.result} />}
          </li>
        ))}
      </ol>
      <div className="row">
        {['queued', 'running', 'waiting_approval'].includes(task.status) && <button onClick={() => act('cancel')}>Cancel task</button>}
        {['failed', 'cancelled'].includes(task.status) && <button onClick={() => act('retry')}>Retry</button>}
        {undoFiles.length > 0 && <button onClick={undo}>Undo file changes</button>}
        {onSave && task.status === 'completed' && !JSON.stringify(task.steps.map(s => s.template)).includes('step0') && <button onClick={() => onSave(task)}>Save as automation</button>}
      </div>
      <Err text={actionError || error} />
    </article>
  )
}

export function Attach({ onDone, label = 'Add files', multiple = true }: { onDone: (paths: string[]) => void; label?: string; multiple?: boolean }) {
  const input = useRef<HTMLInputElement>(null)
  const { busy, error, run } = useAction()
  return (
    <>
      <button type="button" disabled={busy} onClick={() => input.current!.click()}><Paperclip size={14} />{busy ? 'Uploading…' : label}</button>
      <input ref={input} type="file" hidden multiple={multiple} onChange={e => {
        const files = [...(e.target.files ?? [])]
        e.target.value = ''
        run(async () => { const out = []; for (const f of files) out.push((await upload(f)).path); onDone(out) })
      }} />
      <Err text={error} />
    </>
  )
}

export function Field({ p, value, set }: { p: Param; value: any; set: (v: any) => void }) {
  const v = value ?? p.default ?? ''
  const text = Array.isArray(v) ? v.join('\n') : String(v)
  if (p.type === 'bool') return <label className="check"><input type="checkbox" checked={v === true || v === 'true'} onChange={e => set(e.target.checked)} />{p.label}</label>
  const isFile = p.type === 'path' || p.type === 'list'
  return (
    <label>
      <span>{p.label}{p.required ? '' : ' (optional)'}</span>
      {p.options ? <select value={text} onChange={e => set(e.target.value)}>{p.options.map(o => <option key={o}>{o}</option>)}</select>
        : p.type === 'text' || p.type === 'list' ? <textarea rows={p.type === 'text' ? 4 : 3} value={text} onChange={e => set(e.target.value)} />
          : <input type={p.type === 'int' ? 'number' : 'text'} value={text} onChange={e => set(e.target.value)} />}
      {isFile && /file|path|attachment/.test(p.name) && <span className="row"><Attach label="Upload" multiple={p.type === 'list'} onDone={paths => set(p.type === 'list' ? [text, ...paths].filter(Boolean).join('\n') : paths[0])} /></span>}
    </label>
  )
}

/** A form for one tool. Submitting creates a real task, shown underneath. */
export function ToolCard({ tool }: { tool: Tool }) {
  const [args, setArgs] = useState<Record<string, any>>({})
  const [taskId, setTaskId] = useState('')
  const [preview, setPreview] = useState<any>()
  const { busy, error, run } = useAction()
  const filled = () => Object.fromEntries(Object.entries(args).filter(([, v]) => v !== ''))
  return (
    <details className="tool">
      <summary>
        <span><strong>{tool.title}</strong><small>{tool.description}</small></span>
        {tool.risk !== 'read' && <em>asks first</em>}
      </summary>
      <form onSubmit={e => {
        e.preventDefault()
        run(async () => { setPreview(undefined); setTaskId((await api('/tasks', 'POST', { title: tool.title, steps: [{ tool: tool.name, args: filled() }] })).id) })
      }}>
        {tool.params.map(p => <Field key={p.name} p={p} value={args[p.name]} set={v => setArgs(a => ({ ...a, [p.name]: v }))} />)}
        <div className="row">
          <button className="primary" disabled={busy}>Run</button>
          {tool.has_preview && <button type="button" disabled={busy} onClick={() => run(async () => setPreview(await api('/preview', 'POST', { tool: tool.name, args: filled() })))}>Preview changes</button>}
        </div>
        <Err text={error} />
      </form>
      {preview && (preview.moves.length ? <><p>{preview.count} file(s) would move. Nothing has changed yet.</p><Table rows={preview.moves} /></> : <Empty>Nothing needs to move.</Empty>)}
      {taskId && <TaskView key={taskId} id={taskId} />}
    </details>
  )
}
