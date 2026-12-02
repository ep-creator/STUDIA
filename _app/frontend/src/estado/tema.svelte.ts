// Tema: o Editorial, em claro, escuro ou seguindo o sistema. Preferência só deste navegador.
// Escondidos: cinco temas em degradê, liberados apertando G cinco vezes seguidas (fora de campos de texto).

export type Modo = 'sistema' | 'claro' | 'escuro'
export type Secreto = 'indigo' | 'harbor' | 'low-tide' | 'plum' | 'shrine'

/** Nome mostrado e se o tema é claro ou escuro (decide os controles nativos e o filtro das páginas de livro). */
export const TEMAS_SECRETOS: { valor: Secreto; nome: string; tom: 'claro' | 'escuro' }[] = [
  { valor: 'indigo', nome: 'Indigo hour', tom: 'escuro' },
  { valor: 'harbor', nome: 'Harbor dawn', tom: 'escuro' },
  { valor: 'low-tide', nome: 'Low tide', tom: 'claro' },
  { valor: 'plum', nome: 'Plum ember', tom: 'escuro' },
  { valor: 'shrine', nome: 'Shrine gate', tom: 'escuro' },
]

const CHAVE = 'estudos.tema'
const CHAVE_SEGREDO = 'estudos.temas-secretos'
const MODOS: Modo[] = ['sistema', 'claro', 'escuro']
const SECRETOS = TEMAS_SECRETOS.map((t) => t.valor)

type Preferencia = { modo: Modo; secreto: Secreto | null; desbloqueado: boolean }

function ler(): Preferencia {
  const pref: Preferencia = { modo: 'sistema', secreto: null, desbloqueado: false }
  try {
    pref.desbloqueado = localStorage.getItem(CHAVE_SEGREDO) === '1'
    // Preferências antigas guardavam também a identidade (Padrão ou Editorial): só o modo conta agora
    const salvo = JSON.parse(localStorage.getItem(CHAVE) ?? 'null')
    if (salvo && MODOS.includes(salvo.modo)) pref.modo = salvo.modo
    if (pref.desbloqueado && salvo && SECRETOS.includes(salvo.secreto)) pref.secreto = salvo.secreto
  } catch {
    // armazenamento bloqueado ou valor estragado: fica o padrão
  }
  return pref
}

export const tema = $state(ler())

function sistemaEscuro(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: dark)').matches
}

/** Valor de data-tema. Todos terminam em -claro ou -escuro: o CSS decide os controles nativos por esse final. */
export function temaEfetivo(): string {
  const secreto = TEMAS_SECRETOS.find((t) => t.valor === tema.secreto)
  if (secreto) return `${secreto.valor}-${secreto.tom}`
  const escuro = tema.modo === 'escuro' || (tema.modo === 'sistema' && sistemaEscuro())
  return escuro ? 'editorial-escuro' : 'editorial-claro'
}

export function aplicarTema(): void {
  document.documentElement.dataset.tema = temaEfetivo()
}

function guardar(): void {
  try {
    localStorage.setItem(CHAVE, JSON.stringify(tema.secreto ? { modo: tema.modo, secreto: tema.secreto } : { modo: tema.modo }))
    if (tema.desbloqueado) localStorage.setItem(CHAVE_SEGREDO, '1')
    else localStorage.removeItem(CHAVE_SEGREDO)
  } catch {
    // sem armazenamento: vale só até recarregar
  }
  aplicarTema()
}

/** Claro, escuro ou sistema: volta ao Editorial, saindo de um tema secreto. */
export function escolherModo(modo: Modo): void {
  tema.modo = modo
  tema.secreto = null
  guardar()
}

export function escolherSecreto(secreto: Secreto): void {
  if (!tema.desbloqueado) return
  tema.secreto = secreto
  guardar()
}

/** Liga ou desliga os temas secretos. Ao esconder, quem estava num deles volta ao Editorial. */
export function alternarSegredo(): boolean {
  tema.desbloqueado = !tema.desbloqueado
  if (!tema.desbloqueado) tema.secreto = null
  guardar()
  return tema.desbloqueado
}

const VEZES = 5
const INTERVALO_MS = 1200
let seguidas = 0
let ultima = 0

/**
 * Conta os G apertados em sequência; no quinto (com no máximo 1,2 s entre um e outro) alterna o segredo.
 * Devolve true só nessa hora. Outra tecla, um atalho com Ctrl/Alt/⌘ ou uma pausa longa zeram a conta.
 */
export function contarTecla(e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'altKey' | 'metaKey'>, agora = Date.now()): boolean {
  if (e.key.toLowerCase() !== 'g' || e.ctrlKey || e.altKey || e.metaKey) {
    seguidas = 0
    return false
  }
  seguidas = agora - ultima <= INTERVALO_MS ? seguidas + 1 : 1
  ultima = agora
  if (seguidas < VEZES) return false
  seguidas = 0
  alternarSegredo()
  return true
}

/** Reaplica quando o Windows troca entre claro e escuro (só importa no modo "sistema"). */
export function acompanharSistema(): () => void {
  if (typeof matchMedia !== 'function') return () => {}
  const consulta = matchMedia('(prefers-color-scheme: dark)')
  const mudou = () => aplicarTema()
  consulta.addEventListener('change', mudou)
  return () => consulta.removeEventListener('change', mudou)
}
