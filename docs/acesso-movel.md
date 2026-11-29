# Acesso pelo tablet e celular (Android + Wi-Fi)

[← README](../README.md) · [Guia de uso](guia.md) · [Tecnologia e evolução](tecnologia.md)

---

O STUDIA continua rodando no seu Windows (com seus PDFs e bancos SQLite intactos), e pode ser aberto no navegador ou instalado como app no tablet e no celular Android de qualquer Wi-Fi usando um túnel HTTPS e sua conta pessoal.

## 1. Criar sua conta no PC

1. Dê dois cliques em **`abrir-remoto.bat`** na raiz do projeto (ou rode `.venv\Scripts\python.exe -m estudos --criar-conta` em `_app/backend`).
2. Abra **http://127.0.0.1:8790** no computador.
3. No topo da tela inicial aparece **Criar conta do STUDIA** — escolha seu usuário e uma senha (mínimo de 6 caracteres).
   - A conta fica salva fora do Git, em `_app/.conta.toml`.
   - No próprio computador (`127.0.0.1:8790`, sem túnel) você continua entrando direto; fora do computador o login é obrigatório.

## 2. Acessar de qualquer Wi-Fi (Cloudflare Tunnel)

O jeito mais simples e gratuito de abrir o STUDIA da faculdade ou de qualquer rede é o **Cloudflare Tunnel**:

1. Instale o `cloudflared` no Windows (`winget install Cloudflare.cloudflared`).
2. Deixe **`abrir-remoto.bat`** aberto no PC.
3. Em outro terminal, rode:

```powershell
cloudflared tunnel --url http://127.0.0.1:8790
```

4. Ele gera um link HTTPS (`https://....trycloudflare.com`). Abra esse link no Chrome do tablet ou celular e faça login com sua conta.

### Domínio fixo (opcional)

Se você tiver um domínio próprio no Cloudflare (por exemplo `studia.seudominio.com.br`):
- Crie um túnel nomeado no painel do Cloudflare apontando para `http://127.0.0.1:8790`.
- Libere o domínio em `_app/config.toml`:

```toml
[servidor]
acesso_remoto = true
hosts_permitidos = ["studia.seudominio.com.br"]
```

### Alternativas: Tailscale ou mesma rede Wi-Fi

- **Tailscale:** com o Tailscale ligado no PC e no Android, abra `http://<nome-do-pc>.<sua-rede>.ts.net:8790` (domínios `*.ts.net` já são aceitos no modo remoto).
- **Mesma rede Wi-Fi:** abra `http://<IP-local-do-PC>:8790` (IPs privados da LAN também são aceitos no modo remoto).

> **Dica prática:** para o PC não dormir enquanto você estiver fora de casa, ajuste o plano de energia do Windows para não suspender quando conectado à tomada.

## 3. Instalar como app no Android

1. Abra o link do STUDIA no **Chrome** do Android e faça login.
2. Toque no menu `⋮` → **Adicionar à tela inicial** / **Instalar aplicativo**.
3. Ele abre em tela cheia, com navegação no rodapé no celular e leitor de PDF em imagens de página (sem depender do leitor nativo do Android, que não renderiza PDFs dentro de `<iframe>`).

## 4. Enviar fotos ou prints de resoluções para a IA

Na aba **Ajuda da IA** de qualquer questão (ou na gaveta da IA):

- Toque em **+ foto/print** para escolher imagens da galeria/arquivos ou **câmera** (no celular/tablet) para fotografar sua resolução no caderno.
- No computador ou tablet com teclado, você também pode **colar** um print direto na caixa de texto (`Ctrl V`) ou arrastar a imagem.
- Se quiser, escolha **Dica**, **Caminho**, **Esboço** ou escreva sua dúvida (ex.: *"Onde errei nessa passagem?"*) junto com a foto — o tutor verifica as contas e aponta o primeiro erro sem entregar tudo de graça.
