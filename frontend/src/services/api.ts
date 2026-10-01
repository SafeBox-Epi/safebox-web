const API = '/api'
export const getToken = () => localStorage.getItem('safebox_token')
export const setToken = (value: string) => localStorage.setItem('safebox_token', value)
export const clearToken = () => localStorage.removeItem('safebox_token')

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (getToken()) headers.set('Authorization', `Bearer ${getToken()}`)
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  let response: Response
  try { response = await fetch(`${API}${path}`, { ...options, headers }) }
  catch { throw new Error('Não foi possível conectar ao servidor.') }
  if (response.status === 401 && path !== '/auth/login') {
    clearToken()
    window.dispatchEvent(new Event('safebox-unauthorized'))
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : 'Não foi possível concluir a operação.')
  }
  return response.status === 204 ? undefined as T : response.json()
}

export const json = (value: unknown) => JSON.stringify(value)
export const dateTime = (value: string | null) => value ? new Date(value.endsWith('Z') || value.includes('+') ? value : `${value}Z`).toLocaleString('pt-BR') : '—'
