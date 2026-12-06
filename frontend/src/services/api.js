const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: { 'Content-Type': 'application/json', ...options.headers },
      ...options,
    })
  } catch {
    throw new Error('Backend tidak dapat dihubungi. Pastikan API berjalan di localhost:8000.')
  }

  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = payload.detail
    throw new Error(typeof detail === 'string' ? detail : detail?.message || 'Permintaan gagal diproses.')
  }
  return payload
}

export function getHealth() {
  return request('/api/health')
}

export function getOverview() {
  return request('/api/overview')
}

export function postChat(question) {
  return request('/api/chat', {
    method: 'POST',
    body: JSON.stringify({ question }),
  })
}