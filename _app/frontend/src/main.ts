import { mount } from 'svelte'
import App from './App.svelte'
import { iniciarPwa } from './estado/pwa.svelte'

const app = mount(App, { target: document.getElementById('app')! })
iniciarPwa()

export default app
