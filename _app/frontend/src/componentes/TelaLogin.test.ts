import { render, screen, waitFor } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { auth } from '../estado/auth.svelte'
import TelaLogin from './TelaLogin.svelte'

afterEach(() => vi.unstubAllGlobals())

test('mostra aviso para criar conta no PC quando conta_configurada é falso', () => {
  auth.conta_configurada = false
  render(TelaLogin)
  expect(screen.getByText(/Conta ainda não criada/)).toBeInTheDocument()
})

test('envia usuário e senha, mostra erro no 401 e libera no 200', async () => {
  auth.conta_configurada = true
  auth.acesso_liberado = false
  let tentativa = 0
  vi.stubGlobal('fetch', vi.fn(async () => {
    tentativa += 1
    if (tentativa === 1) {
      return new Response(JSON.stringify({ erro: 'Usuário ou senha incorretos.' }), { status: 401 })
    }
    return new Response(JSON.stringify({
      remoto: true, conta_configurada: true, autenticado: true, acesso_liberado: true, local: false, usuario: 'enzo', nome: 'Enzo',
    }), { status: 200 })
  }))

  const onentrou = vi.fn()
  render(TelaLogin, { onentrou })
  await userEvent.type(screen.getByLabelText('Usuário'), 'enzo')
  await userEvent.type(screen.getByLabelText('Senha'), 'errada')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  expect(await screen.findByText('Usuário ou senha incorretos.')).toBeInTheDocument()

  await userEvent.clear(screen.getByLabelText('Senha'))
  await userEvent.type(screen.getByLabelText('Senha'), 'certa123')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  await waitFor(() => expect(onentrou).toHaveBeenCalledTimes(1))
  expect(auth.acesso_liberado).toBe(true)
})
