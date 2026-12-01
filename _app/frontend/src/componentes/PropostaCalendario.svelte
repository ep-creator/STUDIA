<script lang="ts">
  import type { EventoProposto, PropostaCalendario } from '../api/proposta'
  import { untrack } from 'svelte'
  import { dataCurta } from '../apresentacao'

  let { proposta, alterar, unidades = [] }: {
    proposta: PropostaCalendario
    alterar: (mudar: (p: PropostaCalendario) => void) => void
    unidades?: number[]
  } = $props()

  const NOME: Record<string, string> = {
    aula: 'Aula', extra: 'Aula extra', feriado: 'Feriado', prova: 'Prova', segunda_chamada: 'Segunda chamada', exame_final: 'Exame final',
  }

  // Unidade com algo a conferir já abre; as outras ficam compactas ("14 aulas ▸"). Uma dúvida que aparece depois
  // (nova leitura com "Substituir") abre a unidade também; a que a pessoa fechou depois de ver continua fechada.
  let abertas = $state(new Set<number>())
  let comDuvida = new Set<number>()
  $effect.pre(() => {
    const agora = new Set(proposta.unidades.filter((u) => u.prova?.revisar || u.aulas.some((a) => a.revisar)).map((u) => u.numero))
    const novas = [...agora].filter((n) => !comDuvida.has(n))
    comDuvida = agora
    if (novas.length) abertas = new Set([...untrack(() => abertas), ...novas])
  })
  const opcoesUnidade = $derived([...new Set([...unidades, ...proposta.unidades.map((u) => u.numero)])].sort((a, b) => a - b))

  function abrirFechar(numero: number) {
    const novas = new Set(abertas)
    if (novas.has(numero)) novas.delete(numero)
    else novas.add(numero)
    abertas = novas
  }

  // Cada edição marca o item como conferido: quem decidiu foi a pessoa
  function editar(achar: (p: PropostaCalendario) => EventoProposto | null | undefined, campos: Partial<EventoProposto>) {
    alterar((p) => {
      const e = achar(p)
      if (e) Object.assign(e, campos, { revisar: false })
    })
  }

  function mover(i: number, k: number, destino: number) {
    alterar((p) => {
      const [aula] = p.unidades[i].aulas.splice(k, 1)
      let alvo = p.unidades.find((u) => u.numero === destino)
      if (!alvo) {
        alvo = { numero: destino, aulas: [], prova: null }
        p.unidades.push(alvo)
        p.unidades.sort((a, b) => a.numero - b.numero)
      }
      alvo.aulas.push({ ...aula, revisar: false })
      alvo.aulas.sort((a, b) => a.data.localeCompare(b.data))
    })
  }
</script>

{#snippet linha(e: EventoProposto, achar: (p: PropostaCalendario) => EventoProposto | null | undefined, remover: () => void, unidade: { i: number; k: number; numero: number } | null)}
  <li class:duvida={e.revisar}>
    <span class="nome">{NOME[e.tipo] ?? e.tipo}</span>
    <input type="date" aria-label="data" value={e.data} onchange={(ev) => ev.currentTarget.value && editar(achar, { data: ev.currentTarget.value })} />
    <input type="time" aria-label="início" value={e.hora_inicio ?? ''} onchange={(ev) => editar(achar, { hora_inicio: ev.currentTarget.value || null })} />
    <input type="time" aria-label="fim" value={e.hora_fim ?? ''} onchange={(ev) => editar(achar, { hora_fim: ev.currentTarget.value || null })} />
    {#if unidade}
      <select aria-label="unidade" value={String(unidade.numero)} onchange={(ev) => mover(unidade.i, unidade.k, Number(ev.currentTarget.value))}>
        {#each opcoesUnidade as n (n)}<option value={String(n)}>{n}ª</option>{/each}
      </select>
    {/if}
    {#if e.descricao && e.descricao !== NOME[e.tipo]}<span class="suave descricao">{e.descricao}</span>{/if}
    {#if e.revisar}<span class="conferir">conferir</span>{/if}
    <button class="acao-texto" onclick={remover}>remover</button>
  </li>
{/snippet}

<p>Ano: <b>{proposta.ano ?? 'não encontrado'}</b></p>
{#each proposta.unidades as u, i (u.numero)}
  <section>
    <h3>{u.numero}ª unidade</h3>
    <p>
      prova: <b>{u.prova ? dataCurta(u.prova.data, u.prova.hora_inicio) : 'não encontrada'}</b> ·
      <button class="acao-texto" aria-expanded={abertas.has(u.numero)} onclick={() => abrirFechar(u.numero)}>
        <!-- calendário só de provas: "0 aulas" não diria que a prova se edita aqui -->
        {u.aulas.length ? `${u.aulas.length} aulas` : 'editar'} {abertas.has(u.numero) ? '▾' : '▸'}
      </button>
    </p>
    {#if abertas.has(u.numero)}
      <ul>
        {#if u.prova}
          {@render linha(u.prova, (p) => p.unidades[i].prova, () => alterar((p) => { p.unidades[i].prova = null }), null)}
        {/if}
        {#each u.aulas as a, k (k)}
          {@render linha(a, (p) => p.unidades[i].aulas[k], () => alterar((p) => { p.unidades[i].aulas.splice(k, 1) }), { i, k, numero: u.numero })}
        {/each}
      </ul>
    {/if}
  </section>
{/each}
{#if proposta.eventos.length}
  <section>
    <h3>Gerais</h3>
    <ul>
      {#each proposta.eventos as e, k (k)}
        {@render linha(e, (p) => p.eventos[k], () => alterar((p) => { p.eventos.splice(k, 1) }), null)}
      {/each}
    </ul>
  </section>
{/if}

<style>
  section { border-top: 1px solid color-mix(in srgb, var(--borda) 30%, transparent); padding: 0.5rem 0; }
  h3 { margin: 0 0 0.25rem; font-family: var(--fonte-titulo); font-weight: 500; }
  p { margin: 0.2rem 0; }
  ul { list-style: none; margin: 0.3rem 0 0; padding: 0; display: grid; gap: 0.2rem; }
  li { display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem 0.5rem; padding: 0.1rem 0.3rem; }
  li.duvida { background: color-mix(in srgb, var(--dub) 30%, transparent); }
  .nome { min-width: 6.5rem; }
  .descricao { font-size: 0.85rem; }
  .conferir { color: var(--dub-texto); font-size: 0.85rem; }
  input[type='time'] { width: 6.5rem; }
</style>
