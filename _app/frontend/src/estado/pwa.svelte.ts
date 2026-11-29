type PedidoInstalacao = Event & {
  prompt: () => Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export const pwa = $state({ disponivel: false })
let evento: PedidoInstalacao | null = null
let iniciado = false

export function iniciarPwa(): void {
  if (iniciado || typeof window === 'undefined' || typeof navigator === 'undefined') return
  iniciado = true
  navigator.serviceWorker?.register('/sw.js').catch(() => {})
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    evento = e as PedidoInstalacao
    pwa.disponivel = true
  })
  window.addEventListener('appinstalled', () => {
    evento = null
    pwa.disponivel = false
  })
}

export async function instalarApp(): Promise<void> {
  if (!evento) return
  try {
    await evento.prompt()
    await evento.userChoice
  } finally {
    evento = null
    pwa.disponivel = false
  }
}
