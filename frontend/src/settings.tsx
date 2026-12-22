import { useEffect, useState } from 'react'
import { api } from './api'
import { Err, Table, useAction, useLoad } from './ui'
import { ToolPage } from './pages'

function Provider({ p, reload }: { p: any; reload: () => void }) {
  const [f, setF] = useState({ model: p.model, base: p.base, key: '', preferred: p.preferred })
  const [models, setModels] = useState<string[]>([])
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  useEffect(() => setF(x => ({ ...x, preferred: p.preferred })), [p.preferred])
  const save = async (extra = {}) => { await api('/settings/provider/' + p.id, 'PUT', { ...f, ...extra }); setF(x => ({ ...x, key: '' })); reload() }
  return (
    <details className="tool">
      <summary><span><strong>{p.label}</strong><small>{p.billing}</small></span>{p.model && <em>{p.preferred ? 'preferred' : 'set up'}</em>}</summary>
      <form onSubmit={e => { e.preventDefault(); run(async () => { await save(); setNote('Saved.') }) }}>
        <label><span>Model name</span><input list={'m-' + p.id} value={f.model} onChange={e => setF({ ...f, model: e.target.value })} /><datalist id={'m-' + p.id}>{models.map(m => <option key={m} value={m} />)}</datalist></label>
        <label><span>Server address</span><input value={f.base} onChange={e => setF({ ...f, base: e.target.value })} /></label>
        <label><span>API key {p.has_key ? '(saved; type to replace)' : p.needs_key ? '' : '(not needed)'}</span><input type="password" autoComplete="off" value={f.key} onChange={e => setF({ ...f, key: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={f.preferred} onChange={e => setF({ ...f, preferred: e.target.checked })} />Try this provider first</label>
        <div className="row">
          <button className="primary" disabled={busy}>Save</button>
          <button type="button" disabled={busy} onClick={() => run(async () => { await save(); const found = await api('/settings/provider/' + p.id + '/models'); setModels(found); setNote(`${found.length} models found; pick one in the model box.`) })}>List models</button>
          <button type="button" disabled={busy || !f.model} onClick={() => run(async () => { await save(); const r = await api(`/settings/provider/${p.id}/test`, 'POST'); setNote(r.ok ? 'Working. Reply: ' + r.reply : 'Failed: ' + r.reply) })}>Test</button>
          {p.has_key && <button type="button" onClick={() => run(async () => { await save({ clear_key: true }); setNote('Key removed.') })}>Remove key</button>}
        </div>
        {note && <p>{note}</p>}<Err text={error} />
      </form>
    </details>
  )
}

export function Settings() {
  const { data, error, reload } = useLoad<any>('/settings')
  const [roots, setRoots] = useState<string>()
  const act = useAction()
  // keep the forms mounted while reloading so typed values and open sections survive a save
  const [kept, setKept] = useState<any>()
  useEffect(() => { if (data) setKept(data) }, [data])
  if (!kept) return <Err text={error} />
  const usage = Object.entries<number[]>(kept.usage).map(([model, [calls, input, output]]) => ({ model, calls, input_tokens: input, output_tokens: output }))
  return (
    <>
      <h2>AI providers</h2>
      <p className="muted">Local models are free and private. To use one, install Ollama from ollama.com, run "ollama pull" for a model, then enter its name below. Keys are stored encrypted on this computer.</p>
      {kept.providers.map((p: any) => <Provider key={p.id} p={p} reload={reload} />)}
      {kept.autostart.supported && <>
        <h2>Start with Windows</h2>
        <label className="check"><input type="checkbox" checked={kept.autostart.enabled} disabled={act.busy} onChange={e => act.run(async () => { await api('/settings/autostart', 'PUT', { enabled: e.target.checked }); reload() })} />Run in the background when I sign in, so schedules keep working</label>
      </>}
      <h2>Allowed folders</h2>
      <form onSubmit={e => { e.preventDefault(); act.run(async () => { await api('/settings/roots', 'PUT', { roots: (roots ?? kept.roots.join('\n')).split('\n').map((s: string) => s.trim()).filter(Boolean) }); setRoots(undefined); reload() }) }}>
        <label><span>Everything OS can only read and change files inside these folders (one per line)</span><textarea rows={4} value={roots ?? kept.roots.join('\n')} onChange={e => setRoots(e.target.value)} /></label>
        <div><button className="primary" disabled={act.busy}>Save folders</button></div>
        <Err text={act.error} />
      </form>
      <h2>Model usage</h2>
      {usage.length ? <Table rows={usage} /> : <p className="muted">No AI calls yet.</p>}
      <p className="muted">App data is kept in {kept.data_dir}</p>
    </>
  )
}

export function Email() {
  const { data, reload } = useLoad<any>('/settings')
  const [f, setF] = useState<any>({})
  const { busy, error, run } = useAction()
  const v = { address: '', kind: 'gmail', password: '', ...data?.email, ...f }
  return (
    <>
      {data && <details className="tool" open={!data.has_email_password}>
        <summary><span><strong>Account</strong><small>{data.has_email_password ? data.email.address : 'Not connected'}</small></span></summary>
        <form onSubmit={e => { e.preventDefault(); run(async () => { await api('/settings/email', 'PUT', v); setF({}); reload() }) }}>
          <label><span>Service</span><select value={v.kind} onChange={e => setF({ ...f, kind: e.target.value })}><option value="gmail">Gmail</option><option value="outlook">Outlook / Microsoft 365</option></select></label>
          <label><span>Email address</span><input type="email" required value={v.address} onChange={e => setF({ ...f, address: e.target.value })} /></label>
          <label><span>App password</span><input type="password" autoComplete="off" value={v.password} onChange={e => setF({ ...f, password: e.target.value })} /></label>
          <p className="muted">Use an app password, not your normal password. Gmail: Google Account, Security, 2-Step Verification, App passwords. Some Microsoft accounts no longer allow password sign-in over IMAP and will not connect.</p>
          <div className="row">
            <button className="primary" disabled={busy}>Save account</button>
            {data.has_email_password && <button type="button" onClick={() => run(async () => { await api('/settings/email', 'PUT', { ...v, password: '', clear: true }); reload() })}>Disconnect</button>}
          </div>
          <Err text={error} />
        </form>
      </details>}
      <ToolPage modules={['email']} />
    </>
  )
}

export function Plugins() {
  const { data, error, reload } = useLoad<any[]>('/plugins')
  const [keys, setKeys] = useState<Record<string, Record<string, string>>>({})
  const [manifest, setManifest] = useState('')
  const [version, setVersion] = useState(0)
  const act = useAction()
  const put = (id: string, body: object) => act.run(async () => { await api('/plugins/' + id, 'PUT', body); setKeys(k => ({ ...k, [id]: {} })); setVersion(v => v + 1); reload() })
  return (
    <>
      <p className="muted">Plugins are descriptions of web requests, not programs. Each can only contact the hosts listed, and anything that sends data asks you first.</p>
      <Err text={error || act.error} />
      {data?.map(p => (
        <details className="tool" key={p.id}>
          <summary><span><strong>{p.name} {p.version}</strong><small>{p.description}</small></span><em>{p.enabled ? 'on' : 'off'}</em></summary>
          <form onSubmit={e => { e.preventDefault(); put(p.id, { secrets: keys[p.id] ?? {} }) }}>
            <p>Contacts only: {p.hosts.join(', ')}. Actions: {p.actions.join(', ')}.</p>
            {Object.entries(p.secrets).map(([s, saved]) => <label key={s}><span>{s.replace(/_/g, ' ')} {saved ? '(saved)' : ''}</span><input type="password" autoComplete="off" value={keys[p.id]?.[s] ?? ''} onChange={e => setKeys({ ...keys, [p.id]: { ...keys[p.id], [s]: e.target.value } })} /></label>)}
            <div className="row">
              <button className="primary" disabled={act.busy}>Save settings</button>
              <button type="button" disabled={act.busy} onClick={() => put(p.id, { enabled: !p.enabled })}>{p.enabled ? 'Turn off' : 'Turn on'}</button>
            </div>
          </form>
        </details>
      ))}
      <h2>Install a plugin</h2>
      <form onSubmit={e => { e.preventDefault(); act.run(async () => { await api('/plugins', 'POST', { manifest }); setManifest(''); reload() }) }}>
        <label><span>Paste the plugin's JSON manifest</span><textarea rows={8} required value={manifest} onChange={e => setManifest(e.target.value)} /></label>
        <div><button className="primary" disabled={act.busy}>Install</button></div>
      </form>
      <h2>Actions from enabled plugins</h2>
      <ToolPage key={version} modules={['plugins']} />
    </>
  )
}
