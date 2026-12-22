// The launcher opens the app with #key=... ; the server never hands the key out on its own.
function readToken() {
  const given = location.hash.match(/^#key=([\w-]+)/)?.[1]
  if (given) {
    history.replaceState(null, '', location.pathname)
    localStorage.setItem('eos-key', given)
    return given
  }
  return localStorage.getItem('eos-key') ?? ''
}
const token = readToken()
export const signedIn = () => api('/whoami').then(() => true, () => false)

export async function api<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const form = body instanceof FormData
  const res = await fetch('/api' + path, {
    method,
    headers: { 'x-eos-token': token, ...(body && !form ? { 'content-type': 'application/json' } : {}) },
    body: form ? body : body ? JSON.stringify(body) : undefined,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${res.status})`)
  return data
}

export const fileUrl = (path: string) => `/api/file?path=${encodeURIComponent(path)}&token=${encodeURIComponent(token)}`

export async function upload(file: File): Promise<{ path: string; name: string }> {
  const form = new FormData()
  form.append('file', file)
  return api('/upload', 'POST', form)
}

export type Param = { name: string; type: string; label: string; required: boolean; default: any; options: string[] | null }
export type Tool = { name: string; module: string; title: string; description: string; risk: string; params: Param[]; has_preview: boolean }
export type Step = { tool: string; title: string; args: Record<string, any>; template: Record<string, any>; only_if: string; status: string; result: any; error: string; risk: string; preview: any; digest?: string }
export type Task = { id: string; title: string; status: string; created: number; updated: number; steps: Step[]; planner?: string }
export type TaskRow = Pick<Task, 'id' | 'title' | 'status' | 'created' | 'updated'>
// a sign-in link pasted into an open tab only changes the hash, so reload to read it
addEventListener('hashchange', () => { if (location.hash.startsWith('#key=')) location.reload() })
