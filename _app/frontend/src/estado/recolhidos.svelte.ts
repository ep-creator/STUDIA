// Grupos que abrem e fecham pela setinha (documentos, listas…). Os fechados ficam lembrados neste navegador;
// é só conveniência. Antes da primeira escolha, valem os `padrao` (o que a tela prefere começar fechado).

export function recolhidos(chave: string, padrao: string[] = []) {
  let fechados = $state<string[]>(ler(chave) ?? padrao)
  return {
    aberto: (grupo: string) => !fechados.includes(grupo),
    alternar(grupo: string) {
      fechados = fechados.includes(grupo) ? fechados.filter((g) => g !== grupo) : [...fechados, grupo]
      gravar(chave, fechados)
    },
  }
}

// O contrário: tudo começa fechado e só os que você abriu ficam lembrados (as listas de questões, que são muitas e
// chegam aos montes a cada importação). `mostrar` abre um grupo só por agora, sem lembrar (a lista da questão aberta):
// um de cada vez, e ao recarregar ele volta ao que você escolheu.
export function expansiveis(chave: string) {
  let abertos = $state<string[]>(ler(chave) ?? [])
  let agora = $state<string | null>(null)
  const aberto = (grupo: string) => abertos.includes(grupo) || agora === grupo
  return {
    aberto,
    alternar(grupo: string) {
      if (aberto(grupo)) {
        abertos = abertos.filter((g) => g !== grupo)
        if (agora === grupo) agora = null
      } else abertos = [...abertos, grupo]
      gravar(chave, abertos)
    },
    mostrar(grupo: string) {
      agora = grupo
    },
  }
}

function gravar(chave: string, grupos: string[]) {
  try { localStorage.setItem(chave, JSON.stringify(grupos)) } catch { /* segue sem lembrar */ }
}

function ler(chave: string): string[] | null {
  try {
    const texto = localStorage.getItem(chave)
    if (texto === null) return null
    const salvo = JSON.parse(texto)
    return Array.isArray(salvo) ? salvo : null
  } catch {
    return null
  }
}
