<script lang="ts">
  import { requisitar } from '../api/cliente'
  import type { EstadoAuth } from '../api/tipos'
  import { aplicarEstadoAuth } from '../estado/auth.svelte'
  import { avisar } from '../estado/avisos.svelte'

  let aberto = $state(false)
  let usuario = $state('')
  let nome = $state('')
  let senha = $state('')
  let salvando = $state(false)
  let erro = $state<string | null>(null)

  async function criar(e: SubmitEvent) {
    e.preventDefault()
    if (salvando) return
    erro = null
    salvando = true
    try {
      const estado = await requisitar<EstadoAuth>('POST', '/api/auth/registrar', {
        usuario: usuario.trim(),
        nome: nome.trim(),
        senha,
      })
      aplicarEstadoAuth(estado)
      avisar(`Conta ${estado.usuario} criada para acesso remoto`)
      aberto = false
      senha = ''
    } catch (err) {
      erro = err instanceof Error ? err.message : String(err)
    } finally {
      salvando = false
    }
  }
</script>

<section class="conta-aviso" aria-label="Configurar acesso remoto">
  {#if !aberto}
    <p>
      <span class="suave">Acesso remoto ligado, mas ainda sem conta para entrar pelo celular/tablet.</span>
      <button class="acao-suave" onclick={() => (aberto = true)}>Criar conta do STUDIA</button>
    </p>
  {:else}
    <form class="form-conta" onsubmit={criar}>
      <span class="rotulo">Criar conta do STUDIA</span>
      <div class="campos">
        <label><span>Usuário</span><input bind:value={usuario} autocapitalize="none" required placeholder="enzo" /></label>
        <label><span>Nome</span><input bind:value={nome} placeholder="Enzo" /></label>
        <label><span>Senha (6+ caracteres)</span><input type="password" bind:value={senha} minlength="6" required /></label>
      </div>
      {#if erro}<p class="erro" role="alert">{erro}</p>{/if}
      <div class="botoes">
        <button class="acao-suave" type="submit" disabled={salvando || !usuario.trim() || senha.length < 6}>
          {salvando ? 'Criando…' : 'Salvar conta'}
        </button>
        <button class="acao-texto" type="button" onclick={() => (aberto = false)}>Cancelar</button>
      </div>
    </form>
  {/if}
</section>

<style>
  .conta-aviso { padding: 0.75rem 0; border-top: 1px solid var(--fio); border-bottom: 1px solid var(--fio); margin-bottom: 1.5rem; }
  p { margin: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1rem; }
  .form-conta { display: grid; gap: 0.75rem; }
  .campos { display: grid; grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr)); gap: 0.6rem 1rem; }
  label { display: grid; gap: 0.25rem; font-size: 0.85rem; color: var(--suave); }
  input { border: 0; border-radius: 8px; padding: 0.45rem 0.7rem; background: var(--leve); color: var(--texto); font: inherit; }
  .botoes { display: flex; gap: 1rem; align-items: center; }
  .erro { color: var(--err); font-size: 0.9rem; }
</style>
