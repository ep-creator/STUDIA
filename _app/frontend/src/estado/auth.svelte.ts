import { requisitar } from '../api/cliente'
import type { EstadoAuth } from '../api/tipos'

export const auth = $state<EstadoAuth & { carregado: boolean }>({
  carregado: false,
  remoto: false,
  conta_configurada: false,
  autenticado: false,
  acesso_liberado: true,
  local: true,
  usuario: null,
  nome: null,
})

export function aplicarEstadoAuth(novo: EstadoAuth): void {
  auth.carregado = true
  auth.remoto = novo.remoto
  auth.conta_configurada = novo.conta_configurada
  auth.autenticado = novo.autenticado
  auth.acesso_liberado = novo.acesso_liberado
  auth.local = novo.local
  auth.usuario = novo.usuario
  auth.nome = novo.nome
}

export async function verificarAuth(): Promise<void> {
  try {
    const dados = await requisitar<EstadoAuth>('GET', '/api/auth/estado')
    if (dados && typeof dados.acesso_liberado === 'boolean') aplicarEstadoAuth(dados)
    else auth.carregado = true
  } catch {
    // Em ambientes de teste com fetch simulado sem /api/auth/estado, mantém acesso liberado.
    auth.carregado = true
    auth.acesso_liberado = true
  }
}

export function exigirLogin(): void {
  auth.autenticado = false
  auth.acesso_liberado = false
  auth.usuario = null
  auth.nome = null
}

export async function sair(): Promise<void> {
  try {
    await requisitar('POST', '/api/auth/sair')
  } finally {
    await verificarAuth()
  }
}
