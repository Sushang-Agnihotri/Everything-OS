import { useEffect, useState } from 'react'
import { Bot, CalendarClock, FileSearch, FileText, FolderTree, Globe, History as HistoryIcon, Home as HomeIcon, Mail, Moon, Plug, Settings as SettingsIcon, Sun, Table2, Workflow } from 'lucide-react'
import { Automations, Command, History, Home, Scheduler, ToolPage } from './pages'
import { Email, Plugins, Settings } from './settings'
import { api, signedIn } from './api'

const NAV = [
  ['home', 'Home', HomeIcon, 'What should I do?'],
  ['assistant', 'Assistant', Bot, 'Assistant'],
  ['automations', 'Automations', Workflow, 'Automations'],
  ['browser', 'Browser', Globe, 'Browser agent'],
  ['research', 'Research', FileSearch, 'Research'],
  ['documents', 'Documents', FileText, 'Documents'],
  ['files', 'Files', FolderTree, 'Files'],
  ['data', 'Data', Table2, 'Data workspace'],
  ['email', 'Email', Mail, 'Email'],
  ['scheduler', 'Scheduler', CalendarClock, 'Scheduler'],
  ['plugins', 'Plugins', Plug, 'Plugins'],
  ['history', 'History', HistoryIcon, 'Task history'],
  ['settings', 'Settings', SettingsIcon, 'Settings'],
] as const

const stored = () => { try { return localStorage.getItem('eos-theme') } catch { return null } }

export default function App() {
  const [ok, setOk] = useState<boolean>()
  useEffect(() => { signedIn().then(setOk) }, [])
  if (ok === undefined) return null
  return ok ? <Shell /> : (
    <div className="locked">
      <h1>Everything OS</h1>
      <p>This window is not signed in. Open the app with <strong>start.bat</strong>; it signs this browser in for you.</p>
    </div>
  )
}

function Shell() {
  const [hash, setHash] = useState(location.hash)
  const [theme, setTheme] = useState(stored() ?? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  useEffect(() => {
    const on = () => setHash(location.hash)
    addEventListener('hashchange', on)
    return () => removeEventListener('hashchange', on)
  }, [])
  useEffect(() => {
    // desktop notification for anything new while the app is open
    let seen = Date.now() / 1000
    const id = setInterval(async () => {
      if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return
      const s = await api<{ notifications: { at: number; text: string }[] }>('/status').catch(() => null)
      const fresh = s?.notifications.filter(n => n.at > seen) ?? []
      fresh.forEach(n => new Notification('Everything OS', { body: n.text }))
      if (fresh.length) seen = fresh[0].at
    }, 15000)
    return () => clearInterval(id)
  }, [])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem('eos-theme', theme) } catch { /* storage blocked: theme lasts for this visit */ }
  }, [theme])
  const [route, sub] = hash.slice(1).split('/')
  const page = NAV.find(n => n[0] === route) ?? NAV[0]
  const id = page[0]
  return (
    <div className="shell">
      <nav aria-label="Main">
        <p className="brand">Everything OS<small>Tell it what to do.</small></p>
        {NAV.map(([key, label, Icon]) => <a key={key} href={'#' + key} title={label} aria-current={key === id ? 'page' : undefined}><Icon size={17} /><span>{label}</span></a>)}
        <button className="theme" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>{theme === 'dark' ? <Sun size={17} /> : <Moon size={17} />}<span>{theme === 'dark' ? 'Light theme' : 'Dark theme'}</span></button>
      </nav>
      <main>
        <h1>{page[3]}</h1>
        {id === 'home' && <Home />}
        {/* stays mounted so the conversation survives moving between pages */}
        <div hidden={id !== 'assistant'}><Command /></div>
        {id === 'automations' && <Automations />}
        {id === 'browser' && <><p className="muted">Runs in a visible Edge or Chrome window with a fresh session. It never types passwords or solves CAPTCHAs.</p><ToolPage key={id} modules={['browser']} /></>}
        {id === 'research' && <ToolPage key={id} modules={['web']} />}
        {id === 'documents' && <ToolPage key={id} modules={['documents', 'ai']} />}
        {id === 'files' && <><p className="muted">Nothing is deleted. Every move or rename writes an undo file.</p><ToolPage key={id} modules={['files']} /></>}
        {id === 'data' && <><p className="muted">Your original files are never changed. Results are new files you can download.</p><ToolPage key={id} modules={['data']} /></>}
        {id === 'email' && <Email />}
        {id === 'scheduler' && <Scheduler />}
        {id === 'plugins' && <Plugins />}
        {id === 'history' && <History id={sub} />}
        {id === 'settings' && <Settings />}
      </main>
    </div>
  )
}
