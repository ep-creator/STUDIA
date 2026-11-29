<script lang="ts">
  import { requisitar } from '../api/cliente'
  import type { EstadoAuth } from '../api/tipos'
  import { aplicarEstadoAuth, auth } from '../estado/auth.svelte'
  import Marca from './Marca.svelte'
  import SeletorTema from './SeletorTema.svelte'

  let { onentrou }: { onentrou?: () => void } = $props()

  let usuario = $state('')
  let senha = $state('')
  let enviando = $state(false)
  let erro = $state<string | null>(null)

  async function entrar(e: SubmitEvent) {
    e.preventDefault()
    if (enviando) return
    erro = null
    enviando = true
    try {
      const estado = await requisitar<EstadoAuth>('POST', '/api/auth/entrar', { usuario: usuario.trim(), senha })
      aplicarEstadoAuth(estado)
      senha = ''
      onentrou?.()
    } catch (err) {
      erro = err instanceof Error ? err.message : String(err)
    } finally {
      enviando = false
    }
  }
</script>

<main class="login">
  <div class="topo-login">
    <Marca tamanho="grande" />
    <SeletorTema posicao="topo" />
  </div>

  {#if !auth.conta_configurada}
    <section class="caixa" aria-label="Conta não configurada">
      <h1>Conta ainda não criada</h1>
      <p class="suave">Crie sua conta do STUDIA no computador primeiro (pelo navegador em <code>127.0.0.1:8790</code> ou rodando <code>--criar-conta</code>).</p>
    </section>
  {:else}
    <form class="caixa" onsubmit={entrar}>
      <h1>Entrar</h1>
      <p class="suave">Acesse suas matérias de qualquer aparelho.</p>
      <label>
        <span class="rotulo">Usuário</span>
        <input bind:value={usuario} autocomplete="username" autocapitalize="none" spellcheck="false" required placeholder="seu usuário" />
      </label>
      <label>
        <span class="rotulo">Senha</span>
        <input type="password" bind:value={senha} autocomplete="current-password" required placeholder="••••••" />
      </label>
      {#if erro}<p class="erro" role="alert">{erro}</p>{/if}
      <button class="acao-forte" type="submit" disabled={enviando || !usuario.trim() || !senha}>
        {enviando ? 'Entrando…' : 'Entrar'}
      </button>
    </form>
  {/if}
</main>

<style>
  .login { min-height: 100dvh; max-width: 24rem; margin: 0 auto; padding: 2rem 1.25rem 3rem; display: flex; flex-direction: column; justify-content: center; gap: 2.5rem; }
  .topo-login { display: flex; justify-content: space-between; align-items: center; }
  .caixa { display: grid; gap: 1rem; }
  h1 { font-size: 2rem; margin: 0; }
  p { margin: 0; }
  label { display: grid; gap: 0.3rem; }
  input { width: 100%; border: 0; border-radius: 8px; padding: 0.65rem 0.85rem; background: var(--leve); color: var(--texto); font: inherit; }
  .erro { color: var(--err); font-size: 0.92rem; }
  .acao-forte { justify-self: start; padding: 0.45rem 1.4rem; }
</style>
