// Tema: o Editorial, em claro, escuro ou seguindo o sistema. Preferência só deste navegador.
// Escondidos: vinte temas em degradê, liberados apertando G cinco vezes seguidas (fora de campos de texto).

export type Modo = 'sistema' | 'claro' | 'escuro'
export type Secreto =
  | 'indigo'
  | 'cedar'
  | 'moon'
  | 'kyoto'
  | 'harbor'
  | 'moss'
  | 'yuzu'
  | 'aurora'
  | 'sage'
  | 'kelp'
  | 'low-tide'
  | 'fuji'
  | 'snow'
  | 'lantern'
  | 'tottori'
  | 'autumn'
  | 'persimmon'
  | 'plum'
  | 'shrine'
  | 'red'

/** Nome mostrado, se é claro ou escuro (decide os controles nativos e o filtro das páginas de livro)
 *  e o degradê original, que a bolinha do seletor mostra igual em qualquer tema. Na ordem do original. */
export const TEMAS_SECRETOS: { valor: Secreto; nome: string; tom: 'claro' | 'escuro'; amostra: string }[] = [
  { valor: 'indigo', nome: 'Indigo hour', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #23284e, #403c6e 30%, #826897 55%, #dca29e 80%, #f4c99e)' },
  { valor: 'cedar', nome: 'Cedar smoke', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #1e1a17, #3a312a 30%, #685c50 55%, #a09486 80%, #cec6b9)' },
  { valor: 'moon', nome: 'Moon haze', tom: 'claro',
    amostra: 'linear-gradient(160deg, #3a404e, #a19e99 30%, #e1d8c7 55%, #747883 80%, #222836)' },
  { valor: 'kyoto', nome: 'Kyoto dusk', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #0b1634, #1e3c6e 30%, #8294a8 55%, #ebae7f 80%, #e76c28)' },
  { valor: 'harbor', nome: 'Harbor dawn', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #0f1a30, #253952 30%, #61687b 55%, #b18886 80%, #d9ab9e)' },
  { valor: 'moss', nome: 'Moss light', tom: 'claro',
    amostra: 'linear-gradient(160deg, #dfe3d4, #a7b79c 30%, #5e765e 55%, #223225 80%, #080d09)' },
  { valor: 'yuzu', nome: 'Yuzu grove', tom: 'claro',
    amostra: 'linear-gradient(160deg, #f3efd2, #e8dea1 30%, #cec76f 55%, #99a455 80%, #5c6e3c)' },
  { valor: 'aurora', nome: 'Aurora field', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #89aedb, #9ac79e 30%, #487f48 55%, #0f271a 80%, #060807)' },
  { valor: 'sage', nome: 'Sage horizon', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #0e1a32, #2b4872 30%, #7ca0c4 55%, #9dbb87 80%, #6f9558)' },
  { valor: 'kelp', nome: 'Kelp forest', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #08130f, #15342f 30%, #52664d 55%, #a5a46e 80%, #e3d7a3)' },
  { valor: 'low-tide', nome: 'Low tide', tom: 'claro',
    amostra: 'linear-gradient(160deg, #c9d5c7, #87b1ad 30%, #3d767d 55%, #173d4a 80%, #091a24)' },
  { valor: 'fuji', nome: 'Fuji morning', tom: 'claro',
    amostra: 'linear-gradient(160deg, #f4eae1, #ecc8b8 30%, #c0b6be 55%, #7a89a8 80%, #3e4f7a)' },
  { valor: 'snow', nome: 'Snow country', tom: 'claro',
    amostra: 'linear-gradient(160deg, #d6d9de, #c6cdd5 30%, #9ba2ac 55%, #595f6b 80%, #252932)' },
  { valor: 'lantern', nome: 'Lantern dusk', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #28334f, #656379 30%, #c1ac99 55%, #bea6a4 80%, #8f939e)' },
  { valor: 'tottori', nome: 'Tottori dunes', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #1a2b49, #486285 30%, #b2b4af 55%, #cda371 80%, #a8733f)' },
  { valor: 'autumn', nome: 'Autumn ridge', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #24150e, #5d2e1c 30%, #a45630 55%, #d38d5c 80%, #eac18d)' },
  { valor: 'persimmon', nome: 'Persimmon haze', tom: 'claro',
    amostra: 'linear-gradient(160deg, #c3ccd3, #d3bfb8 30%, #e0a690 55%, #e28157 80%, #d55530)' },
  { valor: 'plum', nome: 'Plum ember', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #290e15, #8f302a 30%, #bc866c 55%, #8cbbc3 80%, #d9d3dd)' },
  { valor: 'shrine', nome: 'Shrine gate', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #10121e, #2d1827 30%, #7c2d32 55%, #c57b72 80%, #e2d3ce)' },
  { valor: 'red', nome: 'Red horizon', tom: 'escuro',
    amostra: 'linear-gradient(160deg, #0b0b0b, #7a2721 30%, #d7585f 55%, #eeb0bd 80%, #c2c7cd)' },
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
